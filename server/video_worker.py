"""Run a single video in a fresh process. No workflow code or URLs from the client."""
import json
import os
from pathlib import Path
import sys

from server.video_models import ROOT, MODELS, location


def run(folder):
    job = json.loads((folder / "video.json").read_text(encoding="utf8"))
    key = job["model"]
    path = location(key)
    os.environ.update(HF_HUB_OFFLINE="1", SSUI_VIDEO_LOCAL=str(path),
                      SSUI_WAN_MODEL_ROOT=str(path.parent.parent),
                      SSUI_H3_NF4_MODEL_ROOT=str(path), SSUI_LTX_MODEL_ROOT=str(path))
    managed = ROOT / ".build/arm64-sources"
    if (managed / "DiffSynth-Studio").is_dir():
        os.environ.setdefault("SSUI_H3_DIFFSYNTH_ROOT", str(managed / "DiffSynth-Studio"))
    if (managed / "site").is_dir():
        os.environ.setdefault("SSUI_H3_DEPS", str(managed / "site"))
    sys.path.insert(0, str(ROOT / "extensions/Video"))
    from ssui.base import Image, Prompt, Video
    from ssui.config import SSUIConfig
    from ss_executor.results import serialize_result
    config = SSUIConfig()("Generate Video")
    values = dict(width=job["width"], height=job["height"], seed=job["seed"], num_frames=job["frames"],
                  num_inference_steps=job["steps"], tiled=job["tiled"], cfg_scale=5.0,
                  switch_diT_boundary=0.9 if key == "a14i" else 0.875,
                  quantization=job["quantization"], cpu_offload=job["offload"],
                  offload="disk" if job["offload"] else "none", image_strength=.8, enhance_prompt=False)
    for name, value in values.items():
        config[name] = value
    options = dict(quantization=job["quantization"], cpu_offload=job["offload"])
    first, last = [Image.load(str(folder / name)) if (folder / name).exists() else None
                   for name in ("first.png", "last.png")]
    prompt, neg = Prompt(job["prompt"]), Prompt(job["negative"])
    if key == "h3":
        from ssui_video.MiniMaxH3 import H3TextToVideo, H3ImageToVideo
        os.environ["SSUI_VIDEO_OUTPUT"] = str(folder)
        video = H3ImageToVideo(config, first, prompt, last) if first else H3TextToVideo(config, prompt)
        Path(video.path).replace(folder / "result.mp4")
        return
    if key == "wan21":
        from ssui_video.Wan21Resident import Wan21Model, Wan21TextToVideo
        frames = Wan21TextToVideo(config, Wan21Model.load(str(path)), prompt, neg)
    elif key in ("wan22", "a14t", "a14i"):
        from ssui_video import Wan22 as wan
        if key == "a14i":
            frames = wan.Wan22I2VA14BImageToVideo(config, wan.Wan22I2VA14BModel.load(**options),
                                                 first, prompt, neg, last)
        elif key == "a14t":
            frames = wan.Wan22T2VA14BTextToVideo(config, wan.Wan22T2VA14BModel.load(**options), prompt, neg)
        else:
            model = wan.Wan22TI2VModel.load(**options)
            frames = (wan.Wan22ImageToVideo(config, model, first, prompt, neg) if first else
                      wan.Wan22TextToVideo(config, model, prompt, neg))
    elif key in ("wan14t", "wan14i"):
        from ssui_video import Wan2 as wan
        frames = (wan.Wan2ImageToVideo(config, wan.Wan2I2VModel.load(**options), first, prompt, neg, last)
                  if first else wan.Wan2TextToVideo(config, wan.Wan2T2VModel.load(**options), prompt, neg))
    elif key == "cog2":
        from ssui_video.CogVideo2B import CogVideo2BModel, CogVideo2BTextToVideo
        frames = CogVideo2BTextToVideo(config, CogVideo2BModel.load(str(path)), prompt, neg)
    elif key == "cog5":
        from ssui_video.CogVideo import CogVideoModel, CogVideoTextToVideo
        frames = CogVideoTextToVideo(config, CogVideoModel.load(**options), prompt, neg)
    elif key in ("hy", "hyi"):
        from ssui_video import Hunyuan as hy
        frames = (hy.HunyuanImageToVideo(config, hy.HunyuanImageToVideoModel.load(**options), first, prompt)
                  if first else hy.HunyuanTextToVideo(config, hy.HunyuanVideoModel.load(**options), prompt))
    elif key in ("ltxt", "ltxi"):
        from ssui_video.LTX2 import LTX2ImageToVideo, LTX2TextToVideo
        frames = (LTX2ImageToVideo(config, first, prompt, neg) if first else
                  LTX2TextToVideo(config, prompt, neg))
    else:
        raise ValueError("Unknown video model")
    if len(frames) != job["frames"]:
        raise RuntimeError(f"Expected {job['frames']} frames, got {len(frames)}")
    import numpy as np
    sample = [np.asarray(frames[i]._image.convert("L")) for i in (0, len(frames)//2, -1)]
    if all(a.std() < 2 for a in sample) or all(np.array_equal(a, sample[0]) for a in sample):
        (folder / "warning").touch()
    result = serialize_result(Video("mp4", frames, fps=MODELS[key][3]), folder)
    Path(result["path"]).replace(folder / "result.mp4")


if __name__ == "__main__":
    run(Path(sys.argv[1]))
