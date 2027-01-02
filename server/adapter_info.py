"""Read only a safetensors header and a small, adjacent preview."""
import base64
from collections import Counter
from io import BytesIO
import json
from pathlib import Path
import os
from functools import lru_cache
import re


def _preview(path):
    for suffix in (".preview.png", ".preview.jpg", ".png", ".jpg", ".jpeg", ".webp"):
        file = path.with_suffix(suffix)
        if file.is_symlink() or not file.is_file():
            continue
        from PIL import Image, ImageOps
        try:
            with Image.open(file) as image:
                if image.width * image.height > 32_000_000:
                    continue
                image.thumbnail((384, 384))
                buf = BytesIO()
                ImageOps.exif_transpose(image).convert("RGB").save(buf, "JPEG", quality=85)
                return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()
        except (OSError, ValueError, Image.DecompressionBombError):
            continue


@lru_cache(maxsize=128)
def _header(path, modified, size):
    # File stat arguments invalidate cached headers when a file is replaced.
    meta = {}
    if path.suffix.lower() == ".safetensors" and path.is_file():
        from safetensors import safe_open
        from safetensors import SafetensorError
        try:
            with safe_open(path, framework="pt", device="cpu") as handle:
                meta = handle.metadata() or {}
        except (OSError, SafetensorError):
            pass
    return meta


def header(path):
    try:
        stat = path.stat()
        return _header(path, stat.st_mtime_ns, stat.st_size)
    except OSError:
        return {}


def available_adapters(installed):
    from server.models import ModelInfo
    models = list(installed)
    known = {os.path.normcase(os.path.abspath(m.path)) for m in models}
    root = Path(os.getenv("SSUI_MODEL_DIR", "models")).expanduser().absolute() / "lora"
    for path in sorted(root.glob("*.safetensors")):
        if path.is_symlink() or os.path.normcase(str(path)) in known:
            continue
        data = header(path)
        base = data.get("ss_base_model_version", "")
        if base in ("sd-1", "sdxl", "flux", "flux-2", "Wan2.2-A14B-t2v", "Wan2.2-A14B-i2v"):
            models.append(ModelInfo(path=str(path), name=data.get("modelspec.title") or path.stem,
                                    base_model=base, tags=["lora"], description=""))
    return models


def adapter_info(path):
    path = Path(path)
    meta = dict(header(path))
    sidecar = path.with_suffix(".civitai.info")
    try:
        if not sidecar.is_symlink() and sidecar.is_file() and sidecar.stat().st_size < 2_000_000:
            data = json.loads(sidecar.read_text(encoding="utf-8-sig"))
            if isinstance(data, dict) and isinstance(data.get("trainedWords"), list):
                meta["trainedWords"] = json.dumps(data["trainedWords"])
    except (ValueError, OSError):
        pass
    triggers = []
    for key in ("modelspec.trigger_phrase", "trigger_words", "trigger_word", "ss_trigger_words", "trainedWords"):
        raw = meta.get(key, "")
        try:
            items = json.loads(raw)
        except ValueError:
            items = None
        for word in items if isinstance(items, list) else re.split(r"[,，\n]", raw):
            if isinstance(word, str) and word.strip() and word.strip() not in triggers:
                triggers.append(word.strip()[:256])
    tags = Counter()
    try:
        groups = json.loads(meta.get("ss_tag_frequency", "{}"))
        for group in groups.values():
            if isinstance(group, dict):
                tags.update({key: int(count) for key, count in group.items()})
    except (ValueError, TypeError, AttributeError, OverflowError):
        pass
    return dict(preview=_preview(path), triggers=triggers[:32], tags=[key for key, _ in tags.most_common(12)],
                rank=meta.get("ss_network_dim"), base=meta.get("ss_base_model_version"),
                title=meta.get("modelspec.title"), steps=meta.get("ss_steps"))
