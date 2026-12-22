"""Shared inference LoRA validation; adapters are applied before offload/quantization."""
import math
from pathlib import Path


def adapter_pairs(path="", weight=1.0):
    """Accept existing scalar inputs or parallel arrays, preserving user order."""
    paths = path if isinstance(path, (list, tuple)) else [path]
    weights = weight if isinstance(weight, (list, tuple)) else [weight] * len(paths)
    if len(paths) != len(weights):
        raise ValueError("LoRA path and weight counts must match")
    pairs = []
    for item, scale in zip(paths, weights):
        if not isinstance(scale, (int, float)) or not math.isfinite(scale):
            raise ValueError("LoRA weight must be finite")
        if not isinstance(item, (str, Path)):
            raise ValueError("Invalid LoRA path")
        name = str(item).strip()
        if name and scale:
            pairs.append((name, scale))
    return pairs


def checkpoints(path="", weight=1.0):
    pairs = adapter_pairs(path, weight)
    for name, _ in pairs:
        if not Path(name).is_file():
            raise FileNotFoundError(f"LoRA checkpoint not found: {name}")
    return pairs


def validate_lora(path="", weight=1.0):
    return bool(checkpoints(path, weight))


def with_loras(model, adapters, *fields):
    """Copy only the descriptors. Share the expensive managed weights."""
    from copy import copy
    result = copy(model)
    for key in fields:
        part = copy(getattr(model, key))
        part.loras = [*part.loras, *adapters]
        setattr(result, key, part)
    return result


def apply_manager_lora(manager, path="", weight=1.0):
    for name, scale in checkpoints(path, weight):
        _apply_manager(manager, name, scale)


def _apply_manager(manager, path, weight):
    from diffsynth.models.utils import load_state_dict
    from diffsynth.models.lora import get_lora_loaders, GeneralLoRAFromPeft
    state = load_state_dict(path)
    matches = []
    for model in manager.model:
        for loader in get_lora_loaders():
            # The legacy generic matcher accepts an empty adapter as a match.
            if isinstance(loader, GeneralLoRAFromPeft) and not loader.get_name_dict(state):
                continue
            result = loader.match(model, state)
            if result is not None:
                matches.append((loader, model, result))
                break
    if not matches:
        raise ValueError(f"LoRA has no compatible target layers: {path}")
    for loader, model, (prefix, resource) in matches:
        if isinstance(loader, GeneralLoRAFromPeft):
            apply_dit_lora(model, path, weight)
        else:
            loader.load(model, state, prefix, alpha=weight, model_resource=resource)


def apply_dit_lora(module, path="", weight=1.0):
    # Keep adapter tensors on CPU until every shape in the stack is checked.
    prepared = [_prepare_dit(module, name, scale) for name, scale in checkpoints(path, weight)]
    for loader, state, scale in prepared:
        loader.load(module, state, alpha=scale)


def apply_wan_pair(high, low, high_path, high_weight, low_path, low_weight, task):
    """Route a paired file once, preserving independent legacy stacks and scales."""
    from safetensors import safe_open
    stacks = [checkpoints(high_path, high_weight), checkpoints(low_path, low_weight)]
    prepared = []
    seen = set()
    for side, stack in enumerate(stacks):
        for path, scale in stack:
            pair = None
            if path.lower().endswith(".safetensors"):
                with safe_open(path, framework="pt", device="cpu") as f:
                    pair = (f.metadata() or {}).get("ssui_pair")
            if not pair:
                target = (high, low)[side]
                prepared.append((target, _prepare_dit(target, path, scale)))
                continue
            if pair != f"wan22.{task}.v1":
                raise ValueError("Wan LoRA task mismatch")
            key = Path(path).resolve()
            if key in seen:
                continue
            seen.add(key)
            for idx, (target, prefix) in enumerate(((high, "high."), (low, "low."))):
                if not stacks[idx] and (high_weight, low_weight)[idx] == 0:
                    continue
                factor = next((w for p, w in stacks[idx] if Path(p).resolve() == key), scale)
                prepared.append((target, _prepare_dit(target, path, factor, prefix)))
    for target, (loader, state, scale) in prepared:
        loader.load(target, state, alpha=scale)


def _prepare_dit(module, path, weight, prefix=""):
    import torch
    from diffsynth.models.utils import load_state_dict
    from diffsynth.lora import GeneralLoRALoader
    state = load_state_dict(path)
    if prefix:
        state = {k[len(prefix):]: v for k, v in state.items() if k.startswith(prefix)}
    # Layer-by-layer FP32 arithmetic also handles FP8 storage on CPU. The loader
    # copies each result into the original parameter dtype before offload wraps it.
    loader = GeneralLoRALoader(device="cpu", torch_dtype=torch.float32)
    targets = loader.get_name_dict(state)
    modules = dict(module.named_modules())
    if not targets or any(name not in modules for name in targets):
        raise ValueError(f"LoRA target layers do not match this model: {path}")
    # Validate every pair before modifying the model.
    for name, (up, down) in targets.items():
        if down not in state:
            raise ValueError(f"Missing LoRA down tensor for {name}")
        a, b = state[up], state[down]
        target = modules[name].weight
        if a.ndim == b.ndim == 4:
            if a.shape[2:] != (1, 1) or b.shape[2:] != (1, 1):
                raise ValueError("Only 1x1 convolution LoRA is supported")
        elif a.ndim != 2 or b.ndim != 2:
            raise ValueError("Unsupported LoRA tensor dimensions")
        expected = (a.shape[0], b.shape[1], *a.shape[2:])
        if a.shape[1] != b.shape[0] or expected != tuple(target.shape):
            raise ValueError(f"LoRA shape mismatch for {name}")
    return loader, state, weight


def apply_diffusers_lora(pipeline, path="", weight=1.0):
    names, weights = [], []
    for index, (filename, scale) in enumerate(checkpoints(path, weight)):
        checkpoint = Path(filename)
        name = f"ssui_{index}" if index else "ssui"
        pipeline.load_lora_weights(str(checkpoint.parent), weight_name=checkpoint.name,
                                   adapter_name=name)
        names.append(name)
        weights.append(scale)
    if names:
        pipeline.set_adapters(names, adapter_weights=weights)


def encoder_patches(encoder, adapters, prefix, cached_weights, quantized=False):
    from contextlib import nullcontext
    if not adapters:
        return nullcontext()
    from backend.patches.layer_patcher import LayerPatcher
    return LayerPatcher.apply_smart_model_patches(
        model=encoder,
        patches=((item.lora.lora.model, item.weight) for item in adapters),
        prefix=prefix,
        dtype=next(encoder.parameters()).dtype,
        cached_weights=cached_weights,
        force_direct_patching=not quantized,
        force_sidecar_patching=quantized,
    )
