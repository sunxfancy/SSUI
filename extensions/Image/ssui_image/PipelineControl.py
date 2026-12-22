"""Local Diffusers ControlNet workflows for SD3.5 and Qwen Image."""
from dataclasses import asdict, dataclass
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from PIL import ImageOps
from ssui import Image, Prompt
from ssui.annotation import param
from ssui.config import SSUIConfig
from ssui.controller import Random, Slider


def _folder(path, config):
    folder = Path(path).expanduser()
    if not path or not (folder / config).is_file():
        raise ValueError(f"Choose a Diffusers folder containing {config}: {path}")
    return folder


@dataclass
class SD35Model:
    model_path: str = ""

    @classmethod
    def load(cls, model_path: str):
        return cls(str(_folder(model_path, "model_index.json")))


@dataclass
class QwenBaseModel(SD35Model):
    transformer_gguf: str = ""

    @classmethod
    def load(cls, model_path: str, transformer_gguf: str = ""):
        folder = _folder(model_path, "model_index.json")
        if transformer_gguf:
            file = Path(transformer_gguf).expanduser()
            if file.suffix.lower() != ".gguf" or not file.is_file():
                raise ValueError("Choose a local Qwen Image transformer GGUF file")
            _folder(folder / "transformer", "config.json")
            return cls(str(folder), str(file))
        return cls(str(folder))

    def load_transformer(self, dtype):
        from diffusers import GGUFQuantizationConfig, QwenImageTransformer2DModel

        return QwenImageTransformer2DModel.from_single_file(
            self.transformer_gguf, config=self.model_path, subfolder="transformer",
            local_files_only=True, torch_dtype=dtype,
            quantization_config=GGUFQuantizationConfig(compute_dtype=dtype),
        )


@dataclass
class PipelineControl:
    path: str = ""
    image_path: str = ""
    weight: float = 1.
    begin_step_percent: float = 0.
    end_step_percent: float = 1.
    preprocess: str = "none"
    resize_mode: str = "just_resize"

    @classmethod
    def load(cls, path: str, image_path: str, **options):
        item = cls(str(_folder(path, "config.json")), image_path, **options)
        if not 0 <= item.begin_step_percent < item.end_step_percent <= 1:
            raise ValueError("Invalid ControlNet interval")
        if not -1 <= item.weight <= 2 or not Path(image_path).is_file():
            raise ValueError("Invalid ControlNet weight or image")
        return item

    @classmethod
    def load_many(cls, controls):
        if not controls:
            raise ValueError("Select at least one ControlNet")
        return [cls.load(**item) for item in controls]

    def prepare(self, size):
        from backend.control_image import control_image
        image = control_image(self.image_path, self.preprocess)
        if self.resize_mode == "crop_resize":
            return ImageOps.fit(image, size)
        if self.resize_mode == "fill_resize":
            return ImageOps.pad(image, size)
        if self.resize_mode not in ("just_resize", "just_resize_simple"):
            raise ValueError("Unsupported ControlNet resize mode")
        return image.resize(size)


class SD35ControlNet(PipelineControl):
    pass


class QwenControlNet(PipelineControl):
    pass


def _pipeline(model, controls, dtype):
    if isinstance(model, QwenBaseModel):
        from diffusers import QwenImageControlNetModel as Network, QwenImageControlNetPipeline as Pipeline
        from diffusers.models.controlnets.controlnet_qwenimage import QwenImageMultiControlNetModel as Multi
    else:
        from diffusers import SD3ControlNetModel as Network, StableDiffusion3ControlNetPipeline as Pipeline
        from diffusers.models.controlnets.controlnet_sd3 import SD3MultiControlNetModel as Multi

    options = dict(torch_dtype=dtype, local_files_only=True, use_safetensors=True)
    paths = [Path(c.path).resolve() for c in controls]
    if isinstance(model, QwenBaseModel):
        # Diffusers applies a single Union network to each image and sums its residuals.
        if len(set(paths)) != 1:
            raise ValueError("Qwen Image requires the same Union model directory for all controls")
        paths = paths[:1]
    nets = [Network.from_pretrained(path, **options) for path in paths]
    controlnet = nets[0] if len(controls) == 1 else Multi(nets)
    if isinstance(model, QwenBaseModel) and model.transformer_gguf:
        options["transformer"] = model.load_transformer(dtype)
    return Pipeline.from_pretrained(model.model_path, controlnet=controlnet, **options)


@param("width", Slider(256, 2048, 64), default=1024)
@param("height", Slider(256, 2048, 64), default=1024)
@param("steps", Slider(1, 80, 1), default=28)
@param("guidance", Slider(1, 15, .1), default=4.)
@param("seed", Random(), default=123454321)
def generate(config: SSUIConfig, model, control, positive: Prompt, negative: Prompt) -> Image:
    if config.is_prepare():
        return Image()
    controls = control if isinstance(control, list) else [control]
    qwen = isinstance(model, QwenBaseModel)
    if not controls or not all(isinstance(c, QwenControlNet if qwen else SD35ControlNet) for c in controls):
        raise ValueError("ControlNet and base model must belong to the same family")
    if qwen and model.transformer_gguf and _isolate_qwen():
        return _run_worker(config, model, controls, positive, negative)
    return _generate_local(config, model, controls, positive, negative)


def _isolate_qwen():
    import torch
    return (sys.platform == "win32" and torch.version.hip and torch.cuda.is_available()
            and os.environ.get("SSUI_QWEN_IN_PROCESS") != "1")


def _run_worker(config, model, controls, positive, negative):
    # Windows ROCm retains private committed memory even after the pipeline and
    # its tensors are gone. Keep the executor alive but bound that memory to one job.
    with tempfile.TemporaryDirectory(prefix="ssui-qwen-") as tmp:
        output = Path(tmp) / "result.png"
        request = dict(config={k: config[k] for k in ("width", "height", "steps", "guidance", "seed")},
                       model=asdict(model), controls=[asdict(c) for c in controls],
                       positive=positive.text, negative=negative.text, output=str(output))
        # The executor installs extension roots at runtime. Pass those paths
        # separately from the job and never interpolate prompts into Python code.
        entry = (
            "import json, sys; paths, job = json.load(sys.stdin.buffer); sys.path[:] = paths; "
            "from ssui_image.PipelineControl import _worker_main; _worker_main(**job)"
        )
        completed = subprocess.run(
            [sys.executable, "-I", "-X", "utf8", "-c", entry],
            input=json.dumps([sys.path, request]).encode("utf-8"),
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if completed.returncode or not output.is_file():
            error = output.with_suffix(".txt")
            detail = error.read_text(encoding="utf-8") if error.exists() else "No image produced. See executor log."
            raise RuntimeError(f"Qwen Image worker exited with code {completed.returncode}. {detail}")
        return Image.load(str(output))


def _worker_main(config, model, controls, positive, negative, output):
    import faulthandler
    if os.getenv("SSUI_QWEN_DEBUG"):
        faulthandler.dump_traceback_later(120, repeat=True)
    try:
        result = _generate_local(config, QwenBaseModel(**model), [QwenControlNet(**c) for c in controls],
                                 Prompt(positive), Prompt(negative))
        result._image.save(output)
    except Exception as exc:
        Path(output).with_suffix(".txt").write_text(str(exc), encoding="utf-8")
        raise


def _generate_local(config, model, controls, positive, negative):
    qwen = isinstance(model, QwenBaseModel)
    width, height = int(config["width"]), int(config["height"])
    images = [c.prepare((width, height)) for c in controls]
    pipe = _load_pipeline(model, controls)
    try:
        return _render(pipe, qwen, config, controls, images, positive, negative)
    finally:
        # Accelerate hooks reference their modules. Release them before the next
        # checkpoint load, including when sampling was cancelled.
        pipe.remove_all_hooks()
        del pipe
        _release_memory()


def _release_memory():
    import gc
    import torch
    if torch.cuda.is_available():
        torch.cuda.synchronize()
    gc.collect()
    if torch.cuda.is_available():
        torch.cuda.empty_cache()


def _load_pipeline(model, controls):
    import torch
    qwen = isinstance(model, QwenBaseModel)
    gpu = torch.cuda.is_available()
    dtype = (torch.bfloat16 if torch.cuda.is_bf16_supported() else torch.float16) if gpu else torch.float32
    pipe = _pipeline(model, controls, dtype)
    if gpu:
        if qwen and not model.transformer_gguf and torch.cuda.get_device_properties(0).total_memory < 45 * 1024 ** 3:
            pipe.enable_sequential_cpu_offload()
        else:
            pipe.enable_model_cpu_offload()
    return pipe


def _render(pipe, qwen, config, controls, images, positive, negative):
    import torch
    width, height = int(config["width"]), int(config["height"])
    scales = [c.weight for c in controls]
    guidance = {"true_cfg_scale" if qwen else "guidance_scale": float(config["guidance"])}
    seed = int(config["seed"])
    generator = torch.Generator(device="cpu").manual_seed(seed)
    if qwen:
        # Encoding each control samples the VAE. Keep initial noise independent of the control count.
        guidance["latents"] = pipe.prepare_latents(
            1, pipe.transformer.config.in_channels // 4, height, width,
            pipe.text_encoder.dtype, "cpu", generator,
        )
        generator.manual_seed(seed ^ 0x5A5A5A5A)
    result = pipe(
        prompt=positive.text, negative_prompt=negative.text,
        control_image=images if len(images) > 1 else images[0],
        controlnet_conditioning_scale=scales if len(scales) > 1 else scales[0],
        control_guidance_start=[c.begin_step_percent for c in controls],
        control_guidance_end=[c.end_step_percent for c in controls],
        width=width, height=height, num_inference_steps=int(config["steps"]),
        generator=generator, **guidance,
    )
    return Image(result.images[0])
