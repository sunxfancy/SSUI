"""Read-only BF16 inference for hosts smaller than the H3 checkpoint."""
from contextlib import contextmanager
import json
import mmap
import sys
from pathlib import Path

import torch
from accelerate import init_empty_weights
from safetensors import safe_open
from transformers import AutoConfig, AutoModelForImageTextToText


def mapped_model(root, folder, cls, dtype):
    """Bind checkpoint tensors without reserving Windows copy-on-write commit."""
    path = Path(root) / folder
    with init_empty_weights():
        if cls is AutoModelForImageTextToText:
            model = cls.from_config(AutoConfig.from_pretrained(path), torch_dtype=dtype)
        else:
            model = cls.from_config(cls.load_config(path))
    missing = set(dict(model.named_parameters()))
    for shard in sorted(path.glob("*.safetensors")):
        # Validate the safetensors header and offsets before using read-only views.
        with safe_open(str(shard), framework="pt") as handle:
            names = handle.keys()
        with shard.open("rb") as stream:
            size = int.from_bytes(stream.read(8), "little")
            header = json.loads(stream.read(size))
            data = mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ)
        for name in names:
            if name not in missing:
                raise ValueError(f"Unexpected checkpoint key {name}")
            info = header[name]
            start, end = info["data_offsets"]
            kind = {"BF16": torch.bfloat16, "F32": torch.float32, "F16": torch.float16}[info["dtype"]]
            view = torch.frombuffer(data, dtype=kind, offset=8 + size + start,
                                    count=(end - start) // kind.itemsize).reshape(info["shape"])
            parent, _, key = name.rpartition(".")
            module = model.get_submodule(parent)
            if module.get_parameter(key).shape != view.shape:
                raise ValueError(f"Shape mismatch for {name}")
            module.register_parameter(key, torch.nn.Parameter(view.to(dtype), requires_grad=False))
            if kind == dtype and end - start >= 1024 * 1024:
                module.get_parameter(key)._h3_source = (shard, 8 + size + start)
            missing.remove(name)
    if missing:
        raise ValueError(f"Missing {len(missing)} parameters including {sorted(missing)[:3]}")
    return model.eval()


def _read(param, view):
    source = getattr(param, "_h3_source", None)
    if source is None:
        return view
    # Read whole tensors instead of faulting small pages during a GPU copy.
    path, offset = source
    buf = torch.empty_like(view, device="cpu")
    target = memoryview(buf.view(torch.uint8).numpy()).cast("B")
    with path.open("rb") as f:
        f.seek(offset)
        if f.readinto(target) != len(target):
            raise IOError(f"Short checkpoint read at {path}:{offset}")
    return buf


def _free_vram(device):
    free, total = torch.cuda.mem_get_info(device)
    if sys.platform == "win32" and torch.version.hip:
        # HIP on Windows can miss allocations from other processes. Use the
        # busiest adapter conservatively when no PCI-to-LUID mapping is available.
        try:
            import win32pdh as pdh
            query = pdh.OpenQuery()
            try:
                _, adapters = pdh.EnumObjectItems(None, None, "GPU Adapter Memory", 100)
                counters = [pdh.AddCounter(query, rf"\GPU Adapter Memory({a})\Dedicated Usage")
                            for a in adapters]
                pdh.CollectQueryData(query)
                used = max(pdh.GetFormattedCounterValue(c, pdh.PDH_FMT_LARGE)[1] for c in counters)
                free = min(free, total - used)
            finally:
                pdh.CloseQuery(query)
        except Exception as error:
            print(f"GPU counters unavailable, skipping extra VRAM cache: {error}")
            return 0
    return max(0, free)


@contextmanager
def denoise_cache(model, timesteps, device):
    # The exact same distinct timesteps and embedding shapes as velocity().
    if not hasattr(model, "_h3_blocks") or len(timesteps) < 2:
        yield None
        return
    import psutil
    state = {"step": 0, "host": {}, "gpu": set()}
    try:
        model._h3_state = state
        for block, params, host in model._h3_blocks:
            proj = block.adaln_proj
            for param in proj.parameters():
                param.data = _read(param, param.detach()).to(device)
            proj._h3_table = [proj(emb) for emb in timesteps]
            proj._h3_state = state
            for param, src in zip(params, host):
                param.data = src
        torch.cuda.empty_cache()
        # Leave room for activations, one incoming block and other applications.
        gpu = _free_vram(device) - 5 * 2**30
        for block, params, host in model._h3_blocks:
            skip = set(map(id, block.adaln_proj.parameters()))
            pairs = [(p, s) for p, s in zip(params, host) if id(p) not in skip]
            size = sum(s.nbytes for p, s in pairs)
            if size <= gpu:
                for p, s in pairs:
                    p.data = _read(p, s).to(device)
                state["gpu"].add(block)
                gpu -= size
            elif psutil.virtual_memory().available > size + 7 * 2**30:
                state["host"][block] = {id(p): _read(p, s) for p, s in pairs}
        print(f"Cached blocks: {len(state['gpu'])} GPU, {len(state['host'])} RAM")
        yield state
    finally:
        del model._h3_state
        for block, params, host in model._h3_blocks:
            for param, src in zip(params, host):
                param.data = src
            proj = block.adaln_proj
            if hasattr(proj, "_h3_table"):
                del proj._h3_table, proj._h3_state
        state.clear()


def stream_layers(model, blocks, device):
    """Keep small shared modules resident. Restore each block's original file views."""
    if blocks is getattr(model, "transformer_blocks", None):
        model._h3_blocks = []
    streamed = set()
    for block in blocks:
        params = tuple(block.parameters())
        streamed.update(map(id, params))
        host = tuple(p.detach() for p in params)

        if hasattr(model, "_h3_blocks"):
            model._h3_blocks.append((block, params, host))

        def load(module, inputs, params=params, host=host):
            state = getattr(model, "_h3_state", None)
            if state and module in state["gpu"]:
                return
            skip = set(map(id, module.adaln_proj.parameters())) if state else set()
            cache = state["host"].get(module) if state else None
            for param, src in zip(params, host):
                if id(param) not in skip:
                    param.data = (cache[id(param)] if cache else _read(param, src)).to(device)

        def release(module, inputs, result, params=params, host=host):
            state = getattr(model, "_h3_state", None)
            if state and module in state["gpu"]:
                return
            for param, src in zip(params, host):
                param.data = src

        block.register_forward_pre_hook(load)
        block.register_forward_hook(release, always_call=True)
    for param in model.parameters():
        if id(param) not in streamed:
            param.data = param.data.to(device)
    for buffer in model.buffers():
        buffer.data = buffer.data.to(device)
