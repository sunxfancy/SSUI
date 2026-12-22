"""Isolated, single-GPU Studio jobs. Clients pass image bytes, never output paths."""
import base64
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
from typing import Literal
import uuid

from fastapi import APIRouter, HTTPException, Depends, Request
from pydantic import BaseModel, Field, model_validator

def desktop_only(request: Request):
    origin = request.headers.get("origin")
    if origin and origin not in {"http://localhost:1420", "http://127.0.0.1:1420",
                                 "http://localhost:7420", "http://127.0.0.1:7420",
                                 "http://tauri.localhost", "https://tauri.localhost", "tauri://localhost",
                                 "http://localhost:7422", "http://127.0.0.1:7422"}:
        raise HTTPException(403, "Desktop requests only")


router = APIRouter(prefix="/api/studio", dependencies=[Depends(desktop_only)])
_lock = threading.Lock()
_active = None
_key = None


def occupied(key, finished=False):
    """Wait for GPU teardown only for the worker that produced this result."""
    process = _active
    if process is None or process.poll() is not None:
        return False
    if key == _key and finished:
        try:
            process.wait(timeout=.5)
            return False
        except subprocess.TimeoutExpired:
            pass
    return True


class Adapter(BaseModel):
    path: str = Field(pattern=r"(?i)\.safetensors$")
    weight: float = Field(default=1, ge=-1, le=2)


class Guide(BaseModel):
    kind: Literal["ControlNet", "IP"]
    path: str = Field(min_length=1)
    encoder: str = ""
    image: str = Field(min_length=1)
    weight: float = Field(default=.7, ge=-1, le=2)
    begin: float = Field(default=0, ge=0)
    end: float = Field(default=1, le=1)
    preprocess: Literal["none", "canny"] = "none"

    @model_validator(mode="after")
    def valid(self):
        if self.begin >= self.end:
            raise ValueError("0 ≤ start < end ≤ 1")
        if self.kind == "IP" and (not self.encoder or not self.path.lower().endswith(".safetensors")):
            raise ValueError("Select IP-Adapter safetensors and vision encoder")
        return self


class Sample(BaseModel):
    start_frame: int = Field(default=0, ge=0, le=1000000)
    image: str
    caption: str = ""


class Resume(BaseModel):
    job: str = Field(pattern=r"^[a-f0-9]{32}$")
    step: int = Field(gt=0, le=100000)


class Expert(BaseModel):
    rank: int = Field(default=4, ge=1, le=128)
    lr: float = Field(default=.0001, gt=0, le=.1)
    steps: int = Field(default=100, ge=1, le=99999)


class Job(BaseModel):
    high: Expert = Field(default_factory=Expert)
    low: Expert = Field(default_factory=Expert)
    low_base: str = ""
    task: Literal["t2v", "i2v"] = "t2v"
    resume: Resume | None = None
    pause_at: int = Field(default=0, ge=0, le=100000)
    family: Literal["SD1", "SDXL", "Wan21", "Wan22_5B", "Wan22_A14B"] = "SD1"
    frames: int = Field(default=17, ge=5, le=81)
    base: str = Field(pattern=r"(?i)\.safetensors$")
    mode: Literal["train", "generate"] = "generate"
    prompt: str = ""
    negative: str = ""
    width: int = Field(default=512, ge=256, le=2048, multiple_of=64)
    height: int = Field(default=512, ge=256, le=2048, multiple_of=64)
    cfg: float = Field(default=7, ge=1, le=30)
    steps: int = Field(default=12, ge=1, le=100000)
    seed: int = Field(default=42, ge=0, le=4294967295)
    name: str = Field(default="adapter", pattern=r"^[\w-]{1,100}$")
    trigger: str = ""
    rank: int = Field(default=4, ge=1, le=128)
    resolution: int = Field(default=512, ge=256, le=1024, multiple_of=64)
    lr: float = Field(default=.0001, gt=0, le=.1)
    interval: int = Field(default=0, ge=0)
    images: list[Sample] = Field(default_factory=list)
    guides: list[Guide] = Field(default_factory=list, max_length=8)
    loras: list[Adapter] = Field(default_factory=list, max_length=16)

    @model_validator(mode="after")
    def valid(self):
        if self.family == "Wan22_A14B":
            if not self.low_base.lower().endswith(".safetensors") or Path(self.base).resolve() == Path(self.low_base).resolve():
                raise ValueError("请选择两个不同的 A14B 专家")
            self.steps = self.high.steps + self.low.steps
            if self.steps > 100000:
                raise ValueError("总步数不能超过 100000")
        if self.family.startswith("Wan"):
            if self.mode != "train" or self.frames % 4 != 1:
                raise ValueError("Wan 训练帧数须为 4n+1")
            if self.family == "Wan21" and Path(self.base).name != "diffusion_pytorch_model.safetensors":
                raise ValueError("请选择 Wan 2.1 T2V 1.3B 的 diffusion_pytorch_model.safetensors")
            if any(Path(s.image).suffix.lower() not in {".mp4", ".mov", ".webm", ".avi"} for s in self.images):
                raise ValueError("请选择视频数据集")
        if self.mode == "train" and (self.loras or self.guides):
            raise ValueError("训练需要未挂载适配器的底模")
        if self.resume and (self.mode != "train" or self.resume.step >= self.steps):
            raise ValueError("续训总步数必须大于检查点步数")
        if self.mode == "train" and (not self.images or not self.trigger.strip()):
            raise ValueError("请选择数据集并填写触发词")
        if self.mode == "generate" and self.steps > 500:
            raise ValueError("Maximum sampling steps is 500")
        return self


def decode_image(data):
    from PIL import Image, ImageOps

    try:
        raw = base64.b64decode(data.partition(",")[2], validate=True)
        with Image.open(io.BytesIO(raw), formats=["PNG", "JPEG", "WEBP"]) as image:
            if image.width * image.height > 32000000:
                raise ValueError()
            return ImageOps.exif_transpose(image).convert("RGB")
    except (OSError, ValueError, Image.DecompressionBombError):
        raise ValueError("Invalid image")


def encode_image(image):
    buf = io.BytesIO()
    image.save(buf, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


@router.post("/edges")
def edges(sample: Sample):
    from PIL import Image
    import cv2
    import numpy as np
    try:
        gray = decode_image(sample.image).convert("L")
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    return encode_image(Image.fromarray(cv2.Canny(np.asarray(gray), 100, 200)))


def root():
    return Path(os.getenv("SSUI_MODEL_DIR", "models")).expanduser().resolve() / ".studio"


@router.post("/jobs")
def start(job: Job):
    global _active, _key
    with _lock:
        if _active and _active.poll() is None:
            raise HTTPException(409, "GPU 正在执行另一项 Studio 任务")
        for path in [job.base, *([job.low_base] if job.family == "Wan22_A14B" else []), *(a.path for a in job.loras), *(g.path for g in job.guides),
                     *(g.encoder for g in job.guides if g.kind == "IP")]:
            p = Path(path)
            if not (p.is_file() and p.suffix.lower() == ".safetensors" or
                    p.is_dir() and any(p.glob("*.safetensors"))):
                raise HTTPException(422, "缺少模型或格式不支持 " + path)
        if job.resume:
            source = directory(job.resume.job) / f"{job.resume.step}.resume.safetensors"
            if not source.is_file() or source.is_symlink():
                raise HTTPException(404, "训练状态不存在，旧版推理权重不能用于续训")
        folder = root() / uuid.uuid4().hex
        folder.mkdir(parents=True)
        (folder / "job.json").write_text(job.model_dump_json(), encoding="utf8")
        with (folder / "run.log").open("wb") as log:
            _active = subprocess.Popen([sys.executable, "-m", "server.studio_worker", str(folder)],
                                       stdout=log, stderr=subprocess.STDOUT,
                                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        _key = folder.name
        return folder.name


def directory(key):
    if len(key) != 32 or not all(c in "0123456789abcdef" for c in key) or not (root() / key).is_dir():
        raise HTTPException(404)
    return root() / key


@router.get("/jobs/{key}")
def status(key: str):
    folder = directory(key)
    file = folder / "state.json"
    state = json.loads(file.read_text(encoding="utf8")) if file.exists() else {"phase": "loading"}
    with _lock:
        current = key == _key
        running = current and occupied(key, state["phase"] in ("done", "error", "cancelled", "interrupted"))
    if running and state["phase"] in ("done", "error", "cancelled", "interrupted"):
        return dict(state, phase="finishing")
    if state["phase"] == "done":
        state["preview"] = "data:image/png;base64," + base64.b64encode((folder / "result.png").read_bytes()).decode()
    elif state["phase"] not in ("error", "cancelled", "interrupted") and not running:
        return dict(state, phase="interrupted", error="训练进程已退出，可从完整检查点继续" if state.get("resumeSteps")
                    else "Worker exited. " + str(folder / "run.log"))
    return state


@router.post("/jobs/{key}/{action}")
def control(key: str, action: Literal["pause", "resume", "cancel", "suspend"]):
    folder = directory(key)
    if action == "resume":
        (folder / "pause").unlink(missing_ok=True)
    else:
        (folder / action).touch()
    return True
