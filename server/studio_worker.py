"""One disposable worker per job, so model caches and attention hooks never leak."""
import hashlib
import importlib
import json
import os
from pathlib import Path
import sys
import time
import traceback
import tempfile

from server.studio import Job, decode_image


def run(folder):
    state = dict(losses=[], checkpoints=[], resumeSteps=[])
    scratch = tempfile.TemporaryDirectory(dir=folder)
    work = Path(scratch.name)

    def update(phase, **fields):
        state.update(phase=phase, **fields)
        temp = folder / "state.tmp"
        temp.write_text(json.dumps(state), encoding="utf8")
        for _ in range(50):
            try:
                temp.replace(folder / "state.json")
                return
            except PermissionError:
                time.sleep(.02)
        raise PermissionError(folder)

    try:
        job = Job.model_validate_json((folder / "job.json").read_bytes())
        (folder / "job.json").unlink()
        from backend.extension_paths import add_extension_path
        from backend.code_trust import trusted_extension
        extensions = Path(__file__).resolve().parents[1] / "extensions"
        for package in extensions.glob("*/ssui_image"):
            if not trusted_extension(package.parent):
                continue
            add_extension_path(package.parent)
            break
        from ssui import Prompt
        from ssui.config import SSUIConfig
        from ssui_image.Training import Training, TrainLora
        import torch
        from safetensors.torch import save_file
        dual = job.family == "Wan22_A14B"
        wan = job.family.startswith("Wan")
        if wan:
            for package in extensions.glob("*/ssui_video"):
                if not trusted_extension(package.parent):
                    continue
                add_extension_path(package.parent)
            from backend.wan_training import train_video, fingerprint_video
        else:
            module = importlib.import_module("ssui_image." + job.family)

        def node(name):
            return getattr(module, job.family + name)

        cfg = SSUIConfig()
        cfg.set_prepared(False)
        model = None if wan else node("Model").load(job.base, lora_path=[a.path for a in job.loras],
                                   lora_weight=[a.weight for a in job.loras])
        if job.mode == "train":
            from backend.training_checkpoint import Checkpoint
            # Compare content, not paths. A moved dataset can resume unchanged.
            identity = job.model_dump(include={"family", "seed", "lr", "resolution", "rank", "trigger", "loras"})
            if dual:
                from backend.wan_dual import SequentialCheckpoint as Checkpoint, train_pair
                from ssui_video._runtime import wan_runtime
                identity = job.model_dump(include={"family", "task", "high", "low", "frames", "seed", "resolution", "trigger"})
            with Path(job.base).open("rb") as base:
                fingerprint = hashlib.file_digest(base, "sha256")
            fingerprint.update(json.dumps(identity, sort_keys=True).encode())
            if wan:
                fingerprint_video(job, fingerprint)
            else:
                data = work / "images"
                data.mkdir()
                for i, item in enumerate(job.images):
                    decode_image(item.image).save(data / f"{i}.png")
                    fingerprint.update(hashlib.sha256((data / f"{i}.png").read_bytes()).digest())
                    fingerprint.update(hashlib.sha256(item.caption.encode()).digest())
                    (data / f"{i}.txt").write_text(item.caption, encoding="utf8")
                opts = Training.load(str(data), job.name, job.trigger, job.steps, job.rank,
                                     job.resolution, job.lr, job.seed)
            source = None
            if job.resume:
                source = folder.parent / job.resume.job / f"{job.resume.step}.resume.safetensors"
            checkpoint = Checkpoint(folder / "{step}.resume.safetensors", fingerprint.hexdigest(),
                                    job.interval, source=source)
            start = time.monotonic()
            import psutil
            parent = psutil.Process().parent()

            def progress(step, loss, params):
                nonlocal start
                # Training has encoded all samples by the first optimizer step.
                # Drop private scratch images before a paused app can be closed.
                if step == checkpoint.start + 1:
                    scratch.cleanup()
                state["losses"] = checkpoint.losses

                def publish():
                    if step in state["resumeSteps"] or step >= job.steps:
                        return
                    if not (folder / f"{step}.resume.safetensors").exists():
                        checkpoint.save()
                    if dual:
                        state["resumeSteps"].append(step)
                        return
                    dest = folder / f"{job.name}-{step}.safetensors"
                    save_file({k: v.detach().cpu() for k, v in params.items()}, str(dest),
                              metadata={"modelspec.trigger_phrase": job.trigger, "ss_steps": str(step)})
                    state["checkpoints"].append(str(dest))
                    state["resumeSteps"].append(step)

                if dual:
                    state["expert"] = "high" if step <= job.high.steps else "low"
                    if step == job.high.steps:
                        publish()
                if step == job.pause_at and step < job.steps:
                    (folder / "pause").touch()
                if (job.interval and step % job.interval == 0 or (folder / "pause").exists()
                        or (folder / "suspend").exists() or not parent or not parent.is_running()):
                    publish()
                update("training" if step < job.steps else "preview", step=step,
                       memory=round(torch.cuda.memory_allocated() / 2**20),
                       eta=round((time.monotonic() - start) * (job.steps - step) / (step - checkpoint.start)))
                if (folder / "pause").exists() and step < job.steps:
                    update("paused")
                    paused = time.monotonic()
                    while (folder / "pause").exists() and not (folder / "cancel").exists() and not (folder / "suspend").exists():
                        if parent is None or not parent.is_running():
                            update("interrupted")
                            raise InterruptedError()
                        time.sleep(.25)
                    start += time.monotonic() - paused
                if step < job.steps and ((folder / "suspend").exists() or not parent or not parent.is_running()):
                    publish()
                    update("interrupted")
                    raise InterruptedError()
                if (folder / "cancel").exists():
                    raise InterruptedError()

            if wan:
                output = folder.parents[1] / "lora" / (job.name + ".safetensors")
                if dual:
                    train_pair(job, output, folder / "result.png", progress, checkpoint, wan_runtime())
                else:
                    train_video(job, output, folder / "result.png", progress, checkpoint)
                update("done", path=str(output))
                return
            image = TrainLora(cfg, model, opts, progress, checkpoint)._image
            state["path"] = str(folder.parents[1] / "lora" / (job.name + ".safetensors"))
        else:
            controls, refs = [], []
            for i, guide in enumerate(job.guides):
                source = work / f"guide{i}.png"
                decode_image(guide.image).save(source)
                kwargs = dict(image_path=str(source), weight=guide.weight,
                              begin_step_percent=guide.begin, end_step_percent=guide.end)
                if guide.kind == "IP":
                    refs.append(node("IPAdapter").load(guide.path, guide.encoder, **kwargs))
                else:
                    controls.append(node("ControlNet").load(guide.path, preprocess=guide.preprocess, **kwargs))
            update("sampling")
            pos, neg = node("Clip")(cfg("clip"), model, Prompt(job.prompt), Prompt(job.negative))
            cfg("latent")["width"], cfg("latent")["height"] = job.width, job.height
            latent = node("Latent")(cfg("latent"))
            cfg("sample")["seed"] = job.seed
            cfg("sample")["steps"] = job.steps
            cfg("sample")["CFG"] = job.cfg
            result = node("Denoise")(cfg("sample"), model, latent, pos, neg,
                                     control=controls or None, ip_adapter=refs or None)
            image = node("LatentDecode")(cfg("decode"), model, result)._image
            state["path"] = str(folder / "result.png")
        image.save(folder / "result.png")
        update("done")
    except InterruptedError:
        if state.get("phase") != "interrupted":
            update("cancelled")
    except Exception as exc:
        traceback.print_exc()
        update("error", error=f"{type(exc).__name__}: {exc}")
    finally:
        (folder / "job.json").unlink(missing_ok=True)
        scratch.cleanup()


if __name__ == "__main__":
    run(Path(sys.argv[1]))
