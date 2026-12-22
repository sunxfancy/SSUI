"""Wan A14B sequential LoRA. Global step numbers span both optimizers."""
import json
from pathlib import Path

import torch
from safetensors import safe_open
from safetensors.torch import save_file

from backend.lora import apply_dit_lora
from backend.lora_training import train_layers
from backend.training_checkpoint import Checkpoint
from backend.wan_training import clip_tensor, encode_5b, load_component, text_root, wan_shards


def shards(path):
    path = Path(path)
    return wan_shards(path) if path.name.startswith("diffusion_pytorch_model-") else [path]


def vae_path(job):
    root = Path(job.base).parent.parent
    return next((p for p in (root / "Wan2.1_VAE.pth", text_root(job) / "Wan2.1_VAE.pth")
                 if p.is_file()), text_root(job) / "Wan2.1_VAE.pth")


def load_expert(path, task, runtime):
    from diffsynth.models.wan_video_dit import WanModel
    weights = {}
    for part in shards(path):
        with safe_open(str(part), framework="pt", device="cpu") as f:
            for key in f.keys():
                if key in weights:
                    raise ValueError(f"Repeated DiT key: {key}")
                weights[key] = f.get_tensor(key).to(runtime["device"], runtime["torch_dtype"])
    _, config = WanModel.state_dict_converter().from_civitai(weights)
    if (config.get("dim"), config.get("num_layers"), config.get("in_dim")) != (
            5120, 40, 16 if task == "t2v" else 36) or config.get("has_image_input"):
        raise ValueError("Expected original Wan 2.2 A14B " + task)
    return load_component(WanModel, weights, runtime)


@torch.no_grad()
def cache_clips(job, runtime):
    from diffsynth.models.wan_video_vae import WanVideoVAE
    prompts = [", ".join(filter(None, (job.trigger.strip(), s.caption.strip()))) for s in job.images]
    contexts = encode_5b(job, prompts, runtime)
    vae = load_component(WanVideoVAE, torch.load(vae_path(job), weights_only=True,
                         mmap=True, map_location="cpu"), runtime)
    clips = []
    for sample in job.images:
        video = clip_tensor(sample.image, job.frames, job.resolution, sample.start_frame)
        video = video.to(runtime["torch_dtype"])
        def encode(x):
            return vae.encode(x, device=runtime["device"], tiled=True).cpu()
        clean = encode(video)
        condition = None
        if job.task == "i2v":
            video[:, :, 1:] = 0
            mask = torch.zeros_like(clean[:, :4])
            mask[:, :, :1] = 1
            condition = torch.cat([mask, encode(video)], dim=1)
        clips.append((clean, condition))
    return contexts, clips, vae.cpu()


class SequentialCheckpoint(Checkpoint):
    """Carry the completed first expert in every second-stage restart file."""
    prior = None

    def bind(self, adapters, optimizer, generator, losses, steps):
        super().bind(adapters, optimizer, generator, losses, steps)
        if self.prior is not None and self.source:
            # Adam bias correction counts only updates of the low expert.
            for param in adapters.values():
                optimizer.state[param]["step"].fill_(self.start - len(self.prior))
        if self.prior is not None and not self.source:
            losses.extend(self.prior)
            self.start = len(losses)


def prior_stage(cp, step, boundary):
    with safe_open(str(cp.source), framework="pt", device="cpu") as f:
        meta = f.metadata()
        if (meta.get("format") != "ssui.adamw.v1" or meta["fingerprint"] != cp.fingerprint
                or int(meta["step"]) != step):
            raise ValueError("不兼容的双专家检查点")
        history = json.loads(meta["losses"])
        if len(history) != step:
            raise ValueError("Invalid loss history")
        if step == boundary:
            weights = {k: f.get_tensor(k) for k in json.loads(meta["names"])}
            cp.source = None
        else:
            weights = {k[5:]: f.get_tensor(k) for k in f.keys() if k.startswith("high.")}
        if not weights:
            raise ValueError("缺少高噪声专家权重")
        return weights, history[:boundary]


def train_pair(job, output, preview, progress, cp, runtime):
    from diffsynth.pipelines.wan_video_new import WanVideoPipeline

    device, dtype = runtime["device"], runtime["torch_dtype"]
    split = .875 if job.task == "t2v" else .9
    boundary = job.high.steps
    resume = job.resume.step if job.resume else 0
    if resume >= boundary:
        high, cp.prior = prior_stage(cp, resume, boundary)
    contexts, clips, vae = cache_clips(job, runtime)
    pipe = WanVideoPipeline(**runtime)
    pipe.scheduler.set_timesteps(12, shift=5)
    x = pipe.generate_noise(clips[0][0].shape, seed=job.seed, rand_device="cpu")
    pair = {}

    for side, path, settings in (("high", job.base, job.high), ("low", job.low_base, job.low)):
        first = side == "high"
        offset = 0 if first else boundary
        net = load_expert(path, job.task, runtime)
        rng = torch.Generator().manual_seed(job.seed + int(not first))

        def predict(z, t, context, condition):
            if condition is not None:
                z = torch.cat([z, condition.to(device)], dim=1)
            return net(z.to(dtype), t.to(dtype), context.to(device, dtype),
                       use_gradient_checkpointing=net.training)

        def loss(step):
            idx = (step - offset) % len(clips)
            clean, condition = clips[idx]
            clean = clean.to(device, torch.float32)
            noise = torch.randn(clean.shape, generator=rng).to(device)
            # Sample integer timesteps to keep BF16 rounding away from the switch.
            cut = int(split * 1000)
            t = torch.randint(cut if first else 0, 1000 if first else cut, (1,), generator=rng).to(device).float()
            t = t.to(dtype).float().clamp(cut if first else 0, 1000 if first else cut - 4)
            prediction = predict(clean.lerp(noise, t / 1000), t, contexts[idx], condition)
            return torch.nn.functional.mse_loss(prediction.float(), noise - clean)

        if first and resume >= boundary:
            weights = high
        else:
            net.train()
            weights, history = train_layers(net, loss, steps=offset + settings.steps,
                rank=settings.rank, lr=settings.lr, seed=job.seed + int(not first),
                progress=progress, checkpoint=cp, generator=rng, wan=True)
            if first:
                cp.source = None
                cp.prior = history.copy()
        pair.update({side + "." + k: v for k, v in weights.items()})
        if first:
            cp.extra = pair.copy()
        temp = preview.parent / (side + ".safetensors")
        save_file(weights, str(temp))
        net.eval()
        apply_dit_lora(net, str(temp))
        temp.unlink()
        with torch.no_grad():
            for ts in pipe.scheduler.timesteps:
                if (ts.item() >= split * 1000) != first:
                    continue
                t = ts.reshape(1).to(device)
                pos = predict(x, t, contexts[0], clips[0][1])
                neg = predict(x, t, contexts[-1], clips[0][1])
                x = pipe.scheduler.step(neg + 5 * (pos - neg), ts, x)
        del net
        if torch.cuda.is_available():
            torch.cuda.empty_cache()

    with torch.no_grad():
        video = pipe.vae_output_to_video(vae.to(device).decode(x, device=device, tiled=True))
    video[0].save(preview, save_all=True, append_images=video[1:], duration=63, loop=0)
    output.parent.mkdir(parents=True, exist_ok=True)
    temp = preview.parent / "pair.safetensors"
    save_file(pair, str(temp), metadata={"ssui_pair": f"wan22.{job.task}.v1",
        "ss_base_model_version": "Wan2.2-A14B-" + job.task, "ss_steps": str(job.steps),
        "ss_network_dim": f"{job.high.rank}/{job.low.rank}", "modelspec.trigger_phrase": job.trigger})
    temp.replace(output)
