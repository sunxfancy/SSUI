"""LongCat-Video generation and continuation via the bundled Wan pipeline."""
from collections import deque
import os
from pathlib import Path

from PIL import Image as PILImage, ImageOps

from ssui.annotation import param
from ssui.base import Image, Prompt, Video
from ssui.config import SSUIConfig
from ssui.controller import Random, Slider, Switch
from ssui.model_memory import run_pipeline
from ._runtime import wan_runtime


def _load(cpu_offload):
    from diffsynth.pipelines.wan_video_new import WanVideoPipeline
    from diffsynth.utils import ModelConfig

    runtime = wan_runtime()
    root = os.getenv("SSUI_WAN_MODEL_ROOT", os.getenv("SSUI_MODEL_DIR", "models"))
    wan = "Wan-AI/Wan2.1-T2V-1.3B"

    def weights(model, pattern):
        return ModelConfig(model_id=model, origin_file_pattern=pattern,
                           local_model_path=root, offload_device="cpu",
                           skip_download=os.getenv("HF_HUB_OFFLINE", "").lower() in ("1", "true", "yes"))

    dit_dir = os.getenv("SSUI_LONGCAT_DIT_DIR")
    if dit_dir:
        shards = sorted(Path(dit_dir).glob("diffusion_pytorch_model*.safetensors"))
        if not shards:
            raise FileNotFoundError(f"No LongCat DiT weights in {dit_dir}")
        dit = ModelConfig(path=[str(p) for p in shards], offload_device="cpu")
    else:
        dit = weights("meituan-longcat/LongCat-Video", "dit/diffusion_pytorch_model*.safetensors")
    pipe = WanVideoPipeline.from_pretrained(
        **runtime,
        model_configs=[
            dit,
            weights(wan, "models_t5_umt5-xxl-enc-bf16.pth"),
            weights(wan, "Wan2.1_VAE.pth"),
        ],
        tokenizer_config=weights(wan, "google/umt5-xxl/"),
    )
    if cpu_offload and runtime["device"] != "cpu":
        pipe.enable_vram_management()
    else:
        pipe.to(runtime["device"])
    return pipe


def _tail(video, limit):
    if video.frames:
        frames = video.frames[-limit:]
    elif video.path:
        import imageio.v2 as imageio

        with imageio.get_reader(video.path) as reader:
            frames = list(deque(reader, maxlen=limit))
    else:
        frames = []
    if not frames:
        raise ValueError("LongCat continuation requires a non-empty video")
    count = (len(frames) - 1) // 4 * 4 + 1
    result = []
    for frame in frames[-count:]:
        if isinstance(frame, Image):
            frame = frame._image
        if not isinstance(frame, PILImage.Image):
            frame = PILImage.fromarray(frame)
        result.append(frame)
    return result


@param("seed", Random(), default=42)
@param("num_frames", Slider(5, 93, 4), default=93)
@param("num_inference_steps", Slider(1, 80, 1), default=50)
@param("height", Slider(64, 1280, 16), default=480)
@param("width", Slider(64, 1280, 16), default=832)
@param("cpu_offload", Switch(), default=True)
@param("tiled", Switch(), default=True)
def LongCatGenerate(config: SSUIConfig, prompt: Prompt, negative_prompt: Prompt,
                    image: Image = None, video: Video = None) -> list[Image]:
    if config.is_prepare():
        return [Image()]
    count = config["num_frames"]
    width, height = config["width"], config["height"]
    if not 5 <= count <= 93 or count % 4 != 1:
        raise ValueError("LongCat requires 4n+1 frames (5..93)")
    if any(n % 16 or not 64 <= n <= 1280 for n in (width, height)):
        raise ValueError("LongCat dimensions must be multiples of 16 in 64..1280")
    if image is not None and video is not None:
        raise ValueError("Choose either a starting image or a video")
    refs = [] if image is None else [image._image]
    if video is not None:
        refs = _tail(video, min(17, count - 4))
    refs = [ImageOps.fit(frame.convert("RGB"), (width, height)) for frame in refs]
    pipe = _load(config["cpu_offload"])
    frames = run_pipeline(
        pipe, prompt=prompt.text, negative_prompt=negative_prompt.text,
        longcat_video=refs or None, height=height, width=width, num_frames=count,
        num_inference_steps=config["num_inference_steps"], seed=config["seed"],
        cfg_scale=2, sigma_shift=1, tiled=config["tiled"],
    )
    # A continuation returns only new frames so it can be appended without overlap.
    start = len(refs) if video is not None else 0
    return [Image(frame) for frame in frames[start:]]
