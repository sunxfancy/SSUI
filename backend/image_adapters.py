"""Image conditioning adapters shared by desktop and script workflows."""
from contextlib import contextmanager
from dataclasses import dataclass
import math
from pathlib import Path

from PIL import Image, ImageOps


def validate_range(weight, begin, end):
    if not math.isfinite(weight) or not -1 <= weight <= 2 or not 0 <= begin < end <= 1:
        raise ValueError("Expected weight in [-1, 2] and 0 <= start < end <= 1")


def control_image(path, preprocess="none"):
    with Image.open(path) as source:
        image = ImageOps.exif_transpose(source).convert("RGB")
    if preprocess == "canny":
        import cv2
        import numpy as np
        return Image.fromarray(cv2.Canny(np.asarray(image.convert("L")), 100, 200)).convert("RGB")
    if preprocess != "none":
        raise ValueError("Unsupported ControlNet preprocessor")
    return image


@dataclass
class Reference:
    path: str
    encoder_path: str
    image: Image.Image
    weight: float
    begin_step_percent: float
    end_step_percent: float

    @classmethod
    def load(cls, path: str, encoder_path: str, image_path: str, weight: float = .7,
             begin_step_percent: float = 0., end_step_percent: float = 1.):
        validate_range(weight, begin_step_percent, end_step_percent)
        if not Path(path).is_file() or Path(path).suffix != ".safetensors":
            raise ValueError("Select IP-Adapter safetensors weights")
        if not encoder_path or not Path(encoder_path).is_dir():
            raise ValueError("Select a local CLIP Vision directory")
        return cls(path, encoder_path, control_image(image_path), weight, begin_step_percent, end_step_percent)

    def encoder(self, device, dtype):
        from transformers import CLIPVisionModelWithProjection
        return CLIPVisionModelWithProjection.from_pretrained(
            self.encoder_path, local_files_only=True, use_safetensors=True, torch_dtype=dtype
        ).eval().to(device)


@contextmanager
def reference_attention(unet, ref, ctx):
    refs = [r for r in (ref if isinstance(ref, list) else [ref]) if r and r.weight]
    if not refs:
        yield
        return
    import torch
    from backend.ip_adapter.ip_adapter import build_ip_adapter
    from backend.stable_diffusion.diffusion.custom_atttention import CustomAttnProcessor2_0, IPAdapterAttentionWeights
    from backend.stable_diffusion.diffusion.regional_ip_data import RegionalIPData

    dtype, device = unet.dtype, unet.device
    adapters, embeddings = [], []
    for item in refs:
        adapter = build_ip_adapter(Path(item.path), torch.device("cpu"), dtype)
        adapter.to(device, dtype)
        adapters.append(adapter)
        positive, negative = adapter.get_image_embeds([item.image], item.encoder(device, dtype))
        embeddings.append({"Positive": positive, "Negative": negative, "Both": torch.cat([negative, positive])})
    original = unet.attn_processors
    processors = dict(original)
    for index, name in enumerate(original):
        if not name.endswith("attn2.processor"):
            continue
        weights = [a.attn_weights.get_attention_processor_weights(index) for a in adapters]
        if any(w.to_k_ip.in_features != unet.config.cross_attention_dim for w in weights):
            raise ValueError("IP-Adapter checkpoint and UNet do not match")
        processors[name] = CustomAttnProcessor2_0([IPAdapterAttentionWeights(w, False) for w in weights])

    def inject(module, args, kwargs):
        mode = ctx.conditioning_mode.name
        embeds = [e[mode].unsqueeze(1) for e in embeddings]
        fraction = ctx.step_index / len(ctx.inputs.timesteps)
        scales = [r.weight if r.begin_step_percent <= fraction < r.end_step_percent else 0. for r in refs]
        mask = torch.ones(1, 1, *kwargs["sample"].shape[-2:], device=device, dtype=dtype)
        kwargs["cross_attention_kwargs"]["regional_ip_data"] = RegionalIPData(
            embeds, scales, [mask] * len(refs), dtype, device)

    hook = unet.register_forward_pre_hook(inject, with_kwargs=True)
    try:
        unet.set_attn_processor(processors)
        yield
    finally:
        hook.remove()
        unet.set_attn_processor(original)
