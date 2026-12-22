"""Low-rank residual training on a frozen diffusion network."""
from contextlib import ExitStack
import math
from pathlib import Path

import torch


def dataset(directory, trigger):
    root = Path(directory)
    if not root.is_dir():
        raise ValueError("Select an image dataset directory")
    rows = []
    for path in sorted(root.iterdir()):
        if not path.is_file() or path.suffix.lower() not in {".png", ".jpg", ".jpeg", ".webp"}:
            continue
        sidecar = path.with_suffix(".txt")
        caption = sidecar.read_text(encoding="utf-8-sig").strip() if sidecar.is_file() else ""
        rows.append((path, ", ".join(item for item in (trigger.strip(), caption) if item)))
    if not rows:
        raise ValueError("Dataset has no training images")
    return rows


def train_layers(net, loss, *, steps, rank, lr, seed, progress=None, checkpoint=None, generator=None, wan=False):
    if steps < 1 or rank < 1 or not 0 < lr <= 1:
        raise ValueError("Invalid LoRA training settings")
    rng = torch.Generator().manual_seed(seed)
    adapters = {}
    losses = []
    with ExitStack() as stack:
        for param in net.parameters():
            if param.requires_grad:
                stack.callback(param.requires_grad_, True)
                param.requires_grad_(False)
        for name, layer in net.named_modules():
            targets = ("self_attn.q", "self_attn.v", "cross_attn.q", "cross_attn.v") if wan else (
                "attn2.to_k", "attn2.to_v", "attn2.to_q", "attn2.to_out.0")
            if not name.endswith(targets):
                continue
            device = layer.weight.device
            down = torch.nn.Parameter(torch.randn(rank, layer.in_features, generator=rng).to(device)
                                      / math.sqrt(layer.in_features))
            up = torch.nn.Parameter(torch.zeros(layer.out_features, rank, device=device))
            if wan:
                adapters[name + ".lora_A.weight"] = down
                adapters[name + ".lora_B.weight"] = up
            else:
                key = "lora_unet_" + name.replace(".", "_")
                adapters[key + ".lora_down.weight"] = down
                adapters[key + ".lora_up.weight"] = up

            def add_delta(module, args, out, a=down, b=up):
                x = args[0].float()
                return out + ((x @ a.T) @ b.T).to(out.dtype)

            stack.callback(layer.register_forward_hook(add_delta).remove)
        if not adapters:
            raise ValueError("No compatible cross-attention layers")
        optimizer = torch.optim.AdamW(adapters.values(), lr=lr, weight_decay=0)
        if checkpoint:
            checkpoint.bind(adapters, optimizer, generator, losses, steps)
        for step in range(len(losses), steps):
            optimizer.zero_grad(set_to_none=True)
            value = loss(step)
            if not torch.isfinite(value):
                raise ValueError("Non-finite diffusion loss")
            value.backward()
            torch.nn.utils.clip_grad_norm_(list(adapters.values()), 1., error_if_nonfinite=True)
            optimizer.step()
            losses.append(value.item())
            if checkpoint and checkpoint.interval and (step + 1) % checkpoint.interval == 0:
                checkpoint.save()
            if progress:
                progress(step + 1, losses[-1], adapters)
            print(f"LoRA {step + 1}/{steps} loss={losses[-1]:.6f}", flush=True)
    return {key: param.detach().cpu() for key, param in adapters.items()}, losses
