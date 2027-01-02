"""Lazy CPU annotators shared by desktop previews and image workflows."""
from functools import lru_cache
import os
from pathlib import Path
from threading import Lock

from PIL import Image, ImageFilter, ImageOps

_NEURAL = {"openpose", "openpose_full", "depth", "hed"}
# Avoid concurrent initialization and CPU activation spikes during stacked previews.
_annotator_lock = Lock()


def _weight(repo, filename):
    default = Path(__file__).resolve().parents[1] / "models"
    root = Path(os.environ.get("SSUI_MODEL_DIR", default)).expanduser()
    local = root / repo / filename
    for candidate in (local, default / repo / filename):
        if candidate.is_file():
            return candidate
    from huggingface_hub import hf_hub_download
    try:
        return Path(hf_hub_download(repo, filename))
    except Exception as exc:
        raise OSError(f"Cannot load {repo}/{filename}. For offline use place it at {local}") from exc


@lru_cache(maxsize=3)
def _annotator(name):
    if name == "openpose":
        import onnxruntime as ort
        from backend.image_util.dw_openpose import DWOpenposeDetector2

        def session(filename):
            options = ort.SessionOptions()
            options.intra_op_num_threads = min(4, os.cpu_count() or 1)
            return ort.InferenceSession(str(_weight("yzd-v/DWPose", filename)), options,
                                        providers=["CPUExecutionProvider"])

        return DWOpenposeDetector2(session("yolox_l.onnx"), session("dw-ll_ucoco_384.onnx"))
    if name == "hed":
        from backend.image_util.hed import HEDEdgeDetector

        weights = _weight("lllyasviel/Annotators", "ControlNetHED.pth")
        return HEDEdgeDetector(HEDEdgeDetector.load_model(weights))
    from transformers import AutoImageProcessor, AutoModelForDepthEstimation

    repo = "depth-anything/Depth-Anything-V2-Small-hf"
    config = _weight(repo, "config.json")
    processor = _weight(repo, "preprocessor_config.json")
    weights = _weight(repo, "model.safetensors")
    if len({p.parent for p in (config, processor, weights)}) != 1:
        raise OSError(f"Incomplete local {repo} directory")
    return (AutoImageProcessor.from_pretrained(weights.parent, local_files_only=True, use_fast=False),
            AutoModelForDepthEstimation.from_pretrained(weights.parent, local_files_only=True).eval())


def _neural_image(image, mode):
    import torch

    size = image.size
    image.thumbnail((1024, 1024))
    if min(image.size) < 16:
        raise ValueError("ControlNet input is too narrow")
    with _annotator_lock, torch.inference_mode():
        if mode.startswith("openpose"):
            full = mode == "openpose_full"
            result = _annotator("openpose").run(image, draw_face=full, draw_hands=full)
            if result.getbbox() is None:
                raise ValueError("OpenPose did not detect a person")
        elif mode == "hed":
            result = _annotator(mode).run(image)
        else:
            processor, model = _annotator(mode)
            out = model(**processor(images=image, return_tensors="pt"))
            depth = processor.post_process_depth_estimation(out, target_sizes=[image.size[::-1]])[0]["predicted_depth"]
            depth = (depth - depth.min()) / (depth.max() - depth.min()).clamp_min(1e-6)
            result = Image.fromarray((depth * 255).byte().numpy())
    return result.convert("RGB").resize(size, Image.Resampling.BILINEAR)


def control_image(path, preprocess="none"):
    with Image.open(path) as source:
        image = ImageOps.exif_transpose(source).convert("RGB")
    if preprocess == "none":
        return image
    if preprocess in _NEURAL:
        return _neural_image(image, preprocess)
    gray = image.convert("L")
    if preprocess == "canny":
        import cv2
        import numpy as np
        gray = Image.fromarray(cv2.Canny(np.asarray(gray), 100, 200))
    elif preprocess == "blur":
        return image.filter(ImageFilter.GaussianBlur(5))
    elif preprocess == "invert":
        return ImageOps.invert(image)
    elif preprocess != "gray":
        raise ValueError("Unknown ControlNet preprocessor")
    return gray.convert("RGB")
