"""Convert Film Studio camera-space renders to Wan inputs. Never extract a client archive."""
import io
import json
from pathlib import Path
from zipfile import ZipFile

from PIL import Image, ImageOps


def read_controls(path, mode, frames, size, start, end, strength, pose_weight, redraw, reference=""):
    if mode not in ("pose", "depth", "both", "previs", "cinema"):
        raise ValueError("Unknown Wan guidance mode")
    if not 0.05 <= strength <= 1.5 or not 0 <= pose_weight <= 1:
        raise ValueError("Invalid guidance weights")
    if not 5 <= frames <= 81 or Path(path).stat().st_size > 96 * 1024**2:
        raise ValueError("Invalid control size")
    with ZipFile(path) as archive:
        def read(name):
            info = archive.getinfo(name)
            if info.file_size > 2 * 1024**2:
                raise ValueError("Control frame too large")
            return archive.read(info)

        meta = json.loads(read("camera.json"))
        if meta["version"] != 1 or len(meta["samples"]) != frames:
            raise ValueError("Control sample count mismatch")
        for i, sample in enumerate(meta["samples"]):
            if sample["frame"] != min(end - 1, start + 3*i):
                raise ValueError("Control time mismatch")

        def channel(name):
            images = []
            for i in range(frames):
                with Image.open(io.BytesIO(read(f"{name}/{i}.png")), formats=["PNG"]) as img:
                    if img.size != (960, 540):
                        raise ValueError("Control resolution mismatch")
                    images.append(img.convert("RGB").resize(size, Image.Resampling.LANCZOS))
            return images

        if mode == "previs":
            if strength >= 1:
                raise ValueError("Previs denoising strength must be below 1")
            return dict(input_video=channel("rgb"), denoising_strength=strength)
        result = dict(vace_scale=strength, vace_video=channel("pose" if mode == "pose" else "depth"))
        if mode == "cinema":
            if not reference or Path(reference).stat().st_size > 16 * 1024**2:
                raise ValueError("Missing or oversized character reference")
            with Image.open(reference, formats=["PNG","JPEG","WEBP"]) as image:
                if image.width * image.height > 16000000:
                    raise ValueError("Reference resolution exceeds 16 megapixels")
                portrait = ImageOps.exif_transpose(image).convert("RGB")
                result["vace_reference_image"] = ImageOps.pad(
                    portrait, size, method=Image.Resampling.LANCZOS, color=(128,128,128))
        if mode in ("both", "cinema"):
            result.update(vace_pose_video=channel("pose"), vace_pose_weight=pose_weight)
            if mode == "both" and redraw < 1:
                result.update(input_video=channel("rgb"), denoising_strength=redraw)
        return result
