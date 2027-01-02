"""Offline test fixture. Only the test runner installs these tiny model factories."""
import json
from pathlib import Path
import sys

import torch
from safetensors.torch import save_file


def setup(root):
    import cv2
    import numpy as np
    root.mkdir(exist_ok=True, parents=True)
    (root / "google/umt5-xxl").mkdir(exist_ok=True, parents=True)
    for name in ["Wan2.1_VAE.pth", "models_t5_umt5-xxl-enc-bf16.pth"]:
        (root / name).write_bytes(b"fixture")
    for i, side in enumerate(["high", "low"]):
        (root / side).mkdir(exist_ok=True)
        save_file({"seed": torch.tensor(24+i)}, str(root / side / "model.safetensors"))
    clip = root / "motion.avi"
    writer = cv2.VideoWriter(str(clip), cv2.VideoWriter_fourcc(*"MJPG"), 16, (64, 64))
    for i in range(12):
        frame = np.zeros((64, 64, 3), np.uint8)
        frame[:, i*4:i*4+12, 2] = 255
        writer.write(frame)
    writer.release()
    job = dict(family="Wan22_A14B", mode="train", task="t2v", trigger="motion",
               base=str(root / "high/model.safetensors"), low_base=str(root / "low/model.safetensors"),
               high=dict(steps=2, rank=2, lr=.001), low=dict(steps=3, rank=3, lr=.002),
               frames=5, resolution=256, interval=1, seed=42, steps=5, name="dualDemo",
               images=[dict(image=str(clip), start_frame=2, caption="moving")])
    config = dict(job, kind="ssui.loratrain", version=1, directory=str(root), rank=4, lr=.0001,
                  pause_at=3, samples=[dict(path=str(clip), start_frame=2, caption="moving")])
    (root / "demo.loratrain").write_text(json.dumps(config), encoding="utf8")
    return job


def tiny(path, task, runtime):
    from diffsynth.models.wan_video_dit import WanModel
    from safetensors.torch import load_file
    torch.manual_seed(int(load_file(str(path))["seed"]))
    return WanModel(dim=96, in_dim=16 if task == "t2v" else 36, ffn_dim=128, out_dim=16,
                    text_dim=32, freq_dim=32, eps=1e-6, patch_size=(1, 2, 2),
                    num_heads=4, num_layers=2, has_image_input=False)


class VAE(torch.nn.Module):
    def decode(self, x, **kwargs):
        return torch.nn.functional.interpolate(x[:, :3], (5, 64, 64)).tanh()


def clips(job, runtime):
    from backend.wan_training import clip_tensor
    torch.manual_seed(12)
    data = []
    for item in job.images:
        x = clip_tensor(item.image, job.frames, 32, item.start_frame)
        z = torch.nn.functional.interpolate(x, (2, 8, 8)).repeat(1, 6, 1, 1, 1)[:, :16]
        data.append((z, None if job.task == "t2v" else torch.ones(1, 20, 2, 8, 8)))
    return [torch.randn(1, 4, 32) for _ in range(len(data)+1)], data, VAE()


def worker(folder):
    from backend.extension_paths import add_extension_path
    from backend import wan_training
    extensions = Path(wan_training.__file__).resolve().parents[1] / "extensions"
    for name in ("Video", "Image", "ImageExtension"):
        if (extensions / name).is_dir():
            add_extension_path(extensions / name)
    print("Using training code:", wan_training.__file__, flush=True)
    from backend import wan_dual
    from ssui_video import _runtime
    from server.studio_worker import run
    from unittest.mock import patch
    threads = torch.get_num_threads()
    try:
        torch.set_num_threads(2)
        with patch.object(wan_dual, "load_expert", tiny), patch.object(wan_dual, "cache_clips", clips), patch.object(
                _runtime, "wan_runtime", return_value=dict(device="cpu", torch_dtype=torch.float32)):
            run(folder)
    finally:
        torch.set_num_threads(threads)


if __name__ == "__main__":
    if sys.argv[1] == "worker":
        worker(Path(sys.argv[2]))
    else:
        import uvicorn
        from fastapi import FastAPI
        from fastapi.middleware.cors import CORSMiddleware
        from server import studio
        import os
        import subprocess
        print("Using API:", studio.__file__, flush=True)
        root = Path("build/dual-fixture").resolve()
        setup(root)
        os.environ["SSUI_MODEL_DIR"] = str(root)
        class Process:
            TimeoutExpired = subprocess.TimeoutExpired
            STDOUT = subprocess.STDOUT
            @staticmethod
            def Popen(cmd, **kwargs):
                return subprocess.Popen([sys.executable, "-m", "tests.wan_dual_fixture", "worker", cmd[-1]], **kwargs)
        studio.subprocess = Process
        app = FastAPI()
        app.add_middleware(CORSMiddleware, allow_origins=["http://tauri.localhost", "https://tauri.localhost",
            "http://localhost:1420", "http://127.0.0.1:1420"], allow_headers=["*"], allow_methods=["*"])
        app.include_router(studio.router)

        @app.get("/api/available_models")
        def available():
            from server.adapter_info import available_adapters
            return available_adapters([])

        @app.get("/api/adapter-info")
        def info(path: str):
            from server.adapter_info import adapter_info
            requested = Path(path).resolve()
            if requested.parent != root / "lora":
                return {}
            return adapter_info(requested)

        uvicorn.run(app, host="127.0.0.1", port=17429)
