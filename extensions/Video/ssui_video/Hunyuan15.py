"""Local HunyuanVideo 1.5 pipelines, independent of the legacy DiffSynth model."""
import os

import torch

from ssui.annotation import param
from ssui.base import Image, Prompt
from ssui.config import SSUIConfig
from ssui.controller import Random, Slider, Switch
from ._runtime import wan_runtime


def _load(mode, cpu_offload):
    from diffusers import HunyuanVideo15ImageToVideoPipeline, HunyuanVideo15Pipeline

    cls = HunyuanVideo15Pipeline if mode == "t2v" else HunyuanVideo15ImageToVideoPipeline
    source = os.environ.get(
        f"SSUI_HUNYUAN15_{mode.upper()}", f"hunyuanvideo-community/HunyuanVideo-1.5-Diffusers-480p_{mode}"
    )
    runtime = wan_runtime()
    pipe = cls.from_pretrained(source, torch_dtype=runtime["torch_dtype"])
    device = runtime["device"]
    if cpu_offload and device.startswith("cuda"):
        pipe.enable_model_cpu_offload(device=device)
    else:
        pipe.to(device)
    pipe.vae.enable_tiling()
    return pipe


@param("seed", Random(), default=42)
@param("num_frames", Slider(5, 121, 4), default=121)
@param("num_inference_steps", Slider(1, 80, 1), default=50)
@param("cpu_offload", Switch(), default=True)
def Hunyuan15Generate(config: SSUIConfig, prompt: Prompt, negative_prompt: Prompt,
                      image: Image = None) -> list[Image]:
    if config.is_prepare():
        return [Image()]
    count = config["num_frames"]
    if not 5 <= count <= 121 or count % 4 != 1:
        raise ValueError("HunyuanVideo 1.5 requires 4n+1 frames (5..121)")
    inputs = {} if image is None else {"image": image._image.convert("RGB")}
    pipe = _load("i2v" if inputs else "t2v", config["cpu_offload"])
    try:
        result = pipe(
            prompt=prompt.text, negative_prompt=negative_prompt.text,
            num_frames=count, num_inference_steps=config["num_inference_steps"],
            generator=torch.Generator(device="cpu").manual_seed(config["seed"]),
            output_type="pil", **inputs,
        )
        return [Image(frame) for frame in result.frames[0]]
    finally:
        pipe.maybe_free_model_hooks()
