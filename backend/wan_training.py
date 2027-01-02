"""Wan 2.1 T2V training with CPU-cached clip and prompt latents."""
import hashlib
import os
import re
from pathlib import Path

import torch
from safetensors.torch import save_file

from backend.lora import apply_dit_lora
from backend.lora_training import train_layers


def wan_shards(base):
    match = re.fullmatch(r"diffusion_pytorch_model-([0-9]{5})-of-([0-9]{5})[.]safetensors", base.name)
    if not match:
        raise ValueError("请选择原版 Wan 2.2 5B DiT 分片")
    count = int(match[2])
    if not 1 <= int(match[1]) <= count <= 128:
        raise ValueError("无效的 DiT 分片编号")
    paths = [base.with_name(f"diffusion_pytorch_model-{i:05d}-of-{count:05d}.safetensors")
             for i in range(1, count + 1)]
    for path in paths:
        if not path.is_file():
            raise ValueError(f"缺少 DiT 分片 {path.name}")
    return paths


def text_root(job):
    root = Path(job.base).parent
    if job.family == "Wan22_A14B":
        root = root.parent
    if job.family in ("Wan22_5B", "Wan22_A14B") and not (root / "models_t5_umt5-xxl-enc-bf16.pth").is_file():
        return Path(os.getenv("SSUI_WAN21_MODEL_DIR", Path(os.getenv("SSUI_MODEL_DIR", "models")) / "wan-mac"))
    return root


def load_component(cls, state, runtime):
    from diffsynth.models.model_manager import load_model_from_single_file

    _, models = load_model_from_single_file(state, [cls.__name__], [cls], "civitai",
                                             runtime["torch_dtype"], runtime["device"])
    return models[0]


def encode_5b(job, prompts, runtime):
    from diffsynth.models.wan_video_text_encoder import WanTextEncoder
    from diffsynth.prompters.wan_prompter import WanPrompter

    text = text_root(job)
    encoder = load_component(WanTextEncoder, torch.load(text / "models_t5_umt5-xxl-enc-bf16.pth",
                             map_location="cpu", weights_only=True, mmap=True), runtime)
    prompter = WanPrompter(tokenizer_path=str(text / "google/umt5-xxl"))
    prompter.fetch_models(encoder)
    return [prompter.encode_prompt(p, device=runtime["device"]).cpu() for p in prompts + [""]]


def load_5b(job, runtime):
    from diffsynth.models.wan_video_dit import WanModel
    from diffsynth.models.wan_video_vae import WanVideoVAE38
    from diffsynth.pipelines.wan_video_new import WanVideoPipeline
    from safetensors import safe_open

    pipe = WanVideoPipeline(**runtime)
    root = Path(job.base).parent
    pipe.vae = load_component(WanVideoVAE38, torch.load(root / "Wan2.2_VAE.pth", map_location="cpu",
                              weights_only=True, mmap=True), runtime)
    state = {}
    for path in wan_shards(Path(job.base)):
        with safe_open(str(path), framework="pt", device="cpu") as shard:
            for key in shard.keys():
                if key in state:
                    raise ValueError(f"Duplicate DiT parameter: {key}")
                state[key] = shard.get_tensor(key).to(runtime["device"], runtime["torch_dtype"])
    _, config = WanModel.state_dict_converter().from_civitai(state)
    if config.get("in_dim") != 48 or config.get("dim") != 3072 or config.get("num_layers") != 30:
        raise ValueError("Expected Wan 2.2 TI2V 5B")
    pipe.dit = load_component(WanModel, state, runtime)
    return pipe


@torch.no_grad()
def preview_5b(pipe, shape, contexts, seed):
    # Replay the cached positive and empty embeddings without reloading UMT5.
    pipe.scheduler.set_timesteps(8, shift=5)
    x = pipe.generate_noise(shape, seed=seed, rand_device="cpu")
    cond, uncond = [contexts[i].to(pipe.device, pipe.torch_dtype) for i in (0, -1)]
    for step in pipe.scheduler.timesteps:
        t = step.reshape(1).to(pipe.device, pipe.torch_dtype)
        pos = pipe.dit(x, t, cond)
        neg = pipe.dit(x, t, uncond)
        x = pipe.scheduler.step(neg + 5 * (pos - neg), step, x)
    pipe.dit = None
    pipe.vae.to(pipe.device)
    return pipe.vae_output_to_video(pipe.vae.decode(x, device=pipe.device, tiled=True))


def fingerprint_video(job, digest):
    digest.update(f"wan21-v1:{job.frames}".encode())
    root = Path(job.base).parent
    text = text_root(job)
    components = [root / "Wan2.1_VAE.pth"]
    if job.family == "Wan22_A14B":
        from backend.wan_dual import shards, vae_path
        high, low = shards(job.base), shards(job.low_base)
        if set(high) & set(low):
            raise ValueError("高低噪声不能使用相同分片")
        components = [vae_path(job), *high, *low]
        components.remove(Path(job.base))
    if job.family == "Wan22_5B":
        components = [root / "Wan2.2_VAE.pth", *wan_shards(Path(job.base))]
        components.remove(Path(job.base))
    for path in (*components, text / "models_t5_umt5-xxl-enc-bf16.pth",
                 *sorted((text / "google/umt5-xxl").glob("*"))):
        if not path.is_dir():
            with path.open("rb") as stream:
                digest.update(hashlib.file_digest(stream, "sha256").digest())
    for sample in job.images:
        if sample.start_frame:
            digest.update(f"start:{sample.start_frame}".encode())
        path = Path(sample.image)
        if not path.is_file():
            raise ValueError(f"找不到视频 {path}")
        with path.open("rb") as stream:
            digest.update(hashlib.file_digest(stream, "sha256").digest())
        digest.update(hashlib.sha256(sample.caption.encode()).digest())


def clip_tensor(path, count, size, start=0):
    import cv2
    cap = cv2.VideoCapture(str(Path(path).resolve()), cv2.CAP_FFMPEG)
    reader = None
    try:
        if not cap.isOpened() or (start and not cap.set(cv2.CAP_PROP_POS_FRAMES, start)):
            # The native Windows ARM64 OpenCV wheel has no linked FFmpeg.
            import imageio.v2 as imageio
            from backend.native_tools import configure_native_tools
            configure_native_tools()
            reader = imageio.get_reader(str(Path(path).resolve()), format="ffmpeg")
            for _ in range(start):
                reader.get_next_data()
        frames = []
        for _ in range(count):
            if reader is None:
                ok, frame = cap.read()
            else:
                frame = cv2.cvtColor(reader.get_next_data(), cv2.COLOR_RGB2BGR)
                ok = True
            if not ok:
                raise ValueError(f"无法解码或视频不足 {count} 帧: {path}")
            h, w = frame.shape[:2]
            d = min(h, w)
            y, x = (h - d) // 2, (w - d) // 2
            crop = cv2.resize(frame[y:y+d, x:x+d], (size, size), interpolation=cv2.INTER_AREA)
            frames.append(torch.from_numpy(cv2.cvtColor(crop, cv2.COLOR_BGR2RGB)))
        return torch.stack(frames).permute(3, 0, 1, 2).unsqueeze(0).float().div_(127.5).sub_(1)
    except (IndexError, StopIteration, EOFError) as exc:
        raise ValueError(f"Video has fewer than {start + count} frames: {path}") from exc
    finally:
        cap.release()
        if reader is not None:
            reader.close()


def train_video(job, output, preview, progress, checkpoint):
    from ssui_video.Wan21 import Wan21T2V13BModel
    from ssui_video._runtime import wan_runtime
    from diffsynth import WanVideoPipeline

    runtime = wan_runtime()
    device, dtype = runtime["device"], runtime["torch_dtype"]
    five = job.family == "Wan22_5B"
    prompts = [", ".join(filter(None, [job.trigger.strip(), s.caption.strip()])) for s in job.images]
    if five:
        with torch.no_grad():
            contexts = encode_5b(job, prompts, runtime)
        pipe = load_5b(job, runtime)
    else:
        model = Wan21T2V13BModel.load_local(str(Path(job.base).parent))
        pipe = WanVideoPipeline.from_model_manager(model.model_manager, **runtime)
        with torch.no_grad():
            pipe.text_encoder.to(device).eval()
            contexts = [pipe.encode_prompt(p)["context"].cpu() for p in prompts]
            pipe.text_encoder.cpu()
    with torch.no_grad():
        pipe.vae.to(device).eval()
        latents = []
        for sample in job.images:
            clip = clip_tensor(sample.image, job.frames, job.resolution, sample.start_frame)
            latents.append(pipe.vae.encode(clip.to(dtype), device=device, tiled=True).cpu())
        pipe.vae.cpu()

    dit = pipe.dit.to(device).train()
    rng = torch.Generator().manual_seed(job.seed)

    def loss(step):
        i = step % len(latents)
        clean = latents[i].to(device=device, dtype=torch.float32)
        noise = torch.randn(clean.shape, generator=rng).to(device)
        t = torch.rand(1, generator=rng).to(device)
        noisy = clean.lerp(noise, t)
        prediction = dit(noisy.to(dtype), (1000 * t).to(dtype), contexts[i].to(device, dtype),
                         use_gradient_checkpointing=True)
        return torch.nn.functional.mse_loss(prediction.float(), noise - clean)

    weights, _ = train_layers(dit, loss, steps=job.steps, rank=job.rank, lr=job.lr, seed=job.seed,
                              progress=progress, checkpoint=checkpoint, generator=rng, wan=True)
    output.parent.mkdir(parents=True, exist_ok=True)
    temp = preview.parent / "trained.safetensors"
    save_file(weights, str(temp), metadata={"modelspec.trigger_phrase": job.trigger,
              "ss_steps": str(job.steps), "ss_base_model_version": "Wan2.2-TI2V-5B" if five else "Wan2.1-T2V-1.3B"})
    dit.eval()
    if not five:
        dit.cpu()
    apply_dit_lora(dit, str(temp))
    if five:
        del dit
        video = preview_5b(pipe, latents[0].shape, contexts, job.seed)
    else:
        pipe.enable_cpu_offload()
        video = pipe(prompt=prompts[0], negative_prompt="", height=job.resolution, width=job.resolution,
                     num_frames=job.frames, num_inference_steps=8, cfg_scale=5, seed=job.seed, tiled=True)
    video[0].save(preview, save_all=True, append_images=video[1:], duration=63, loop=0)
    temp.replace(output)
