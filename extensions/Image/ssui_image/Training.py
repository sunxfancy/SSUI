"""Local SD1 / SDXL cross-attention LoRA training."""
from dataclasses import dataclass
import json
import os
from pathlib import Path
import random
import re
import uuid

import torch
from PIL import Image as PILImage, ImageOps
from safetensors.torch import save_file

from backend.lora_training import dataset, train_layers
from ssui.base import Image, Prompt
from ssui.config import SSUIConfig
from .api.conditioning import create_conditioning, create_sdxl_conditioning


@dataclass
class Training:
    directory: str
    name: str
    trigger: str
    steps: int
    rank: int
    resolution: int
    lr: float
    seed: int

    @staticmethod
    def load(directory: str, name: str, trigger: str, steps: int = 100, rank: int = 4,
             resolution: int = 512, lr: float = .0001, seed: int = 42):
        if not directory.strip() or not trigger.strip() or not re.fullmatch(r"[\w-]{1,100}", name):
            raise ValueError("Enter dataset directory, trigger phrase and a simple output name")
        if not all(type(n) is int for n in (steps, rank, resolution, seed)):
            raise ValueError("Steps, rank, resolution and seed must be integers")
        if not (1 <= steps <= 100000 and 1 <= rank <= 128 and 256 <= resolution <= 1024
                and resolution % 64 == 0 and 0 < lr <= .1):
            raise ValueError("Invalid steps, rank, learning rate or resolution")
        return Training(directory, name, trigger.strip(), steps, rank, resolution, lr, seed)


def train(model, options, output, progress=None, checkpoint=None):
    from diffusers import DDPMScheduler
    from torchvision.transforms.functional import to_tensor
    if model.unet.loras:
        raise ValueError("Train from a base model without active adapters")
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    target = output / (options.name + ".safetensors")
    preview = target.with_suffix(".preview.png")
    if target.exists() or preview.exists():
        raise FileExistsError(target)
    samples = dataset(options.directory, options.trigger)
    random.Random(options.seed).shuffle(samples)
    size = options.resolution
    xl = hasattr(model, "clip2")
    scheduler = DDPMScheduler.from_config(model.unet.scheduler.model.config)
    # Keep encoded data on CPU, independent of the model cache.
    data = []
    for path, caption in samples[:options.steps]:
        with PILImage.open(path) as source:
            image = ImageOps.fit(ImageOps.exif_transpose(source).convert("RGB"), (size, size))
        with torch.no_grad():
            cond = (create_sdxl_conditioning(caption, "", model.clip, model.clip2, size, size, 0, 0, size, size)
                    if xl else create_conditioning(caption, model.clip))
            with model.vae.vae.model_on_device() as (_, vae):
                if xl:
                    vae.to(dtype=torch.float32)
                pixels = (to_tensor(image)[None] * 2 - 1).to(vae.device, vae.dtype)
                latent = vae.encode(pixels).latent_dist.mode() * vae.config.scaling_factor
                if not torch.isfinite(latent).all():
                    raise ValueError("VAE returned non-finite latents")
                data.append((latent.float().cpu(), cond))
    generator = torch.Generator().manual_seed(options.seed)
    with torch.inference_mode(False), torch.enable_grad(), model.unet.unet.model_on_device() as (_, net):
        if getattr(net, "_ssui_int8", False):
            raise ValueError("Training requires an unquantized model")
        device, dtype = net.device, net.dtype

        def loss(step):
            latent, cond = data[step % len(data)]
            t = torch.randint(0, scheduler.config.num_train_timesteps, (1,), generator=generator)
            noise = torch.randn(latent.shape, generator=generator)
            noisy = scheduler.add_noise(latent, noise, t)
            target_noise = noise
            if scheduler.config.prediction_type == "v_prediction":
                target_noise = scheduler.get_velocity(latent, noise, t)
            extra = None
            if xl:
                extra = dict(text_embeds=cond.pooled_embeds.to(device, dtype),
                             time_ids=cond.add_time_ids.to(device, dtype))
            pred = net(noisy.to(device, dtype), t.to(device), cond.embeds.to(device, dtype),
                       added_cond_kwargs=extra).sample
            return torch.nn.functional.mse_loss(pred.float(), target_noise.to(device))

        weights, losses = train_layers(net, loss, steps=options.steps, rank=options.rank,
                                       lr=options.lr, seed=options.seed, progress=progress,
                                       generator=generator, checkpoint=checkpoint)
    metadata = {"modelspec.trigger_phrase": options.trigger, "modelspec.title": options.name,
                "ss_base_model_version": "sdxl" if xl else "sd-1", "ss_steps": str(options.steps),
                "ss_network_dim": str(options.rank), "ss_learning_rate": str(options.lr),
                "ss_seed": str(options.seed), "ssui_loss": json.dumps(losses[-10:])}
    temp = output / (uuid.uuid4().hex + ".tmp")
    try:
        save_file(weights, str(temp), metadata=metadata)
        target.hardlink_to(temp)
    finally:
        temp.unlink(missing_ok=True)
    return target, samples[0][1]


def TrainLora(config, model, options, progress=None, checkpoint=None):
    if config.is_prepare():
        return Image()
    path, caption = train(model, options, Path(os.environ.get("SSUI_MODEL_DIR", "models")).expanduser() / "lora", progress, checkpoint)
    print(f"Saved LoRA: {path.resolve()}", flush=True)
    # Reload the exported file through the normal workflow path so the thumbnail
    # shows an actual prediction, even if the dataset is private.
    if hasattr(model, "clip2"):
        from .SDXL import SDXLLora as Adapter, SDXLMergeLora as merge, SDXLClip as clip
        from .SDXL import SDXLLatent as Latent, SDXLDenoise as denoise, SDXLLatentDecode as decode
    else:
        from .SD1 import SD1Lora as Adapter, SD1MergeLora as merge, SD1Clip as clip
        from .SD1 import SD1Latent as Latent, SD1Denoise as denoise, SD1LatentDecode as decode
    cfg = SSUIConfig()
    cfg.set_prepared(False)
    adapted = merge(cfg("merge"), model, [Adapter.load_one(str(path))])
    pos, neg = clip(cfg("clip"), adapted, Prompt(caption), Prompt(""))
    preview_size = 768 if hasattr(model, "clip2") else 512
    cfg("latent")["width"] = preview_size
    cfg("latent")["height"] = preview_size
    latent = Latent(cfg("latent"))
    cfg("sample")["seed"] = options.seed
    cfg("sample")["steps"] = 12
    sampled = denoise(cfg("sample"), adapted, latent, pos, neg)
    image = decode(cfg("preview"), adapted, sampled)
    with path.with_suffix(".preview.png").open("xb") as output:
        image._image.save(output, format="PNG")
    return image
