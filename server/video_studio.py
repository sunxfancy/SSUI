"""Desktop video jobs share the image studio GPU slot."""
import json
import os
import re
import subprocess
import sys
import time
import uuid
from typing import Literal

from fastapi import HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, model_validator

from server import studio
from server.video_models import MODELS, inventory, router


class VideoJob(BaseModel):
    model: str
    mode: Literal["t", "i"]
    prompt: str = Field(min_length=1, max_length=4000)
    negative: str = Field(default="", max_length=4000)
    first: str = Field(default="", max_length=24_000_000)
    last: str = Field(default="", max_length=24_000_000)
    width: int = Field(ge=128, le=1344, multiple_of=16)
    height: int = Field(ge=128, le=1344, multiple_of=16)
    frames: int = Field(ge=5, le=175)
    steps: int = Field(ge=1, le=60)
    seed: int = Field(ge=0, le=2147483647)
    quantization: Literal["none", "int8", "fp8", "nf4"] = "none"
    offload: bool = True
    tiled: bool = True

    @model_validator(mode="after")
    def validate_options(self):
        key = self.model
        if key not in MODELS or self.mode not in MODELS[key][2] or not self.prompt.strip():
            raise ValueError("模型、输入模式或提示词无效")
        if bool(self.first) != (self.mode == "i") or self.last and (
                not self.first or key not in ("wan14i", "a14i", "h3")):
            raise ValueError("首尾帧与模型不匹配")
        if key == "h3":
            if self.quantization != "nf4" or not self.offload or (self.frames - 5) % 17:
                raise ValueError("H3 需要 NF4、CPU 卸载和 17n+5 帧")
        else:
            stride = 8 if key in ("cog5", "ltxt", "ltxi") else 4
            if (self.frames - 1) % stride or self.frames > (49 if key.startswith("cog") else 81):
                raise ValueError("帧数不符合模型要求")
            if self.quantization == "nf4" or (key in ("wan21", "cog2", "ltxt", "ltxi")
                                              and self.quantization != "none"):
                raise ValueError("量化模式不受支持")
        if key == "cog5" and self.quantization == "fp8":
            raise ValueError("CogVideoX 5B 不支持 FP8")
        multiple = 64 if key == "ltxt" else 32 if key in ("h3","wan22","ltxi") else 16
        if self.width % multiple or self.height % multiple:
            raise ValueError(f"宽高应为 {multiple} 的倍数")
        return self


@router.post("/jobs")
def generate(job: VideoJob):
    item = inventory(job.model)
    if (item["task"] or {}).get("phase") in ("queued", "verifying", "downloading"):
        raise HTTPException(409, "请等待模型下载或校验完成")
    if not item["ready"] or item["issue"]:
        raise HTTPException(409, item["issue"] or "模型文件不完整，请先下载或修复")
    with studio._lock:
        if studio.occupied(None):
            raise HTTPException(409, "GPU 正忙，请稍后重试")
        folder = studio.root() / uuid.uuid4().hex
        images = {}
        for key, data in (("first", job.first), ("last", job.last)):
            if data:
                try:
                    images[key] = studio.decode_image(data)
                except ValueError as exc:
                    raise HTTPException(422, "图片无法解码") from exc
        folder.mkdir(parents=True)
        for name, image in images.items():
            image.save(folder / (name + ".png"))
        config = job.model_dump(exclude={"first","last"})
        config["created"] = time.time()
        (folder / "video.json").write_text(json.dumps(config), encoding="utf8")
        with (folder / "run.log").open("wb") as log:
            studio._active = subprocess.Popen(
                [sys.executable, "-u", "-m", "server.video_worker", str(folder)],
                stdout=log, stderr=subprocess.STDOUT, env=dict(os.environ, PYTHONUTF8="1"),
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        studio._key = folder.name
        return folder.name


def video_dir(key):
    folder = studio.directory(key)
    if not (folder / "video.json").is_file() or folder.is_symlink():
        raise HTTPException(404)
    return folder


@router.get("/jobs/{key}")
def status(key: str):
    folder = video_dir(key)
    config = json.loads((folder / "video.json").read_text(encoding="utf8"))
    state = dict(config, id=key, phase="loading")
    if (folder / "cancel").exists():
        return dict(state, phase="cancelled")
    if (folder / "result.mp4").is_file():
        with studio._lock:
            finishing = studio._key == key and studio.occupied(key, finished=True)
        if (folder / "warning").exists():
            state["warning"] = "抽样画面近乎纯色或静止，请尝试增加步数、换种子或关闭 CPU 卸载。"
        return dict(state, phase="encoding" if finishing else "done")
    with (folder / "run.log").open("rb") as log:
        log.seek(max(0, log.seek(0, 2) - 8192))
        tail = log.read().decode("utf8", errors="replace").strip()
    with studio._lock:
        if studio._key != key or not studio.occupied(key):
            return dict(state, phase="error", error=tail[-700:] or "任务已中断")
    counts = re.findall(r"(?<![0-9])(\d+)\s*/\s*" + str(config["steps"]) + r"\s*\[", tail)
    if counts:
        step = max(map(int, counts))
        elapsed = time.time() - config["created"]
        state.update(phase="sampling" if step < config["steps"] else "encoding", step=step,
                     eta=round(elapsed * (config["steps"] - step) / step) if step else None)
    return state


@router.get("/jobs")
def history():
    files = []
    for f in studio.root().glob("*/video.json"):
        if not re.fullmatch("[0-9a-f]{32}", f.parent.name) or f.parent.is_symlink() or f.is_symlink():
            continue
        try:
            files.append((f.stat().st_mtime, f.parent.name))
        except OSError:
            continue
    jobs = []
    for _, key in sorted(files, reverse=True):
        try:
            jobs.append(status(key))
        except (OSError, ValueError, KeyError, TypeError, HTTPException):
            continue
        if len(jobs) == 40:
            break
    return jobs


@router.get("/jobs/{key}/video")
def video(key: str, download: bool = False):
    path = video_dir(key) / "result.mp4"
    if not path.is_file() or path.is_symlink():
        raise HTTPException(404)
    return FileResponse(path, media_type="video/mp4", filename=f"ssui-{key}.mp4" if download else None)


@router.post("/jobs/{key}/cancel")
def cancel(key: str):
    folder = video_dir(key)
    with studio._lock:
        if studio._key != key or not studio.occupied(key) or (folder / "result.mp4").exists():
            raise HTTPException(409, "任务已经结束")
        import psutil
        process = psutil.Process(studio._active.pid)
        children = process.children(recursive=True)
        (folder / "cancel").touch()
        for child in reversed(children):
            try:
                child.kill()
            except psutil.NoSuchProcess:
                pass
        studio._active.kill()
    return True
