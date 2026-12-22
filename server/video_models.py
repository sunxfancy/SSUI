"""One inventory for the desktop, verified downloads and the inference worker."""
import os
import shutil
import threading
import time
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException

from server.studio import desktop_only
from server.video_files import FILES

router = APIRouter(prefix="/api/studio/video", dependencies=[Depends(desktop_only)])
# id: label, relative directory, supported inputs, playback fps, suggested VRAM
MODELS = {
    "wan22": ("Wan 2.2 · TI2V 5B", "Wan-AI/Wan2.2-TI2V-5B", "ti", 16, 24),
    "h3": ("MiniMax H3 · NF4", "minimax-h3-nf4", "ti", 24, 16),
    "wan21": ("Wan 2.1 · 1.3B", "wan-mac", "t", 8, 16),
    "cog2": ("CogVideoX · 2B", "cogvideo2b", "t", 8, 16),
    "cog5": ("CogVideoX · 5B", "CogVideo/CogVideoX-5b", "t", 8, 24),
    "hy": ("HunyuanVideo", "HunyuanVideo", "t", 24, 32),
    "hyi": ("HunyuanVideo · I2V", "HunyuanVideoI2V", "i", 24, 32),
    "a14t": ("Wan 2.2 · T2V A14B", "Wan-AI/Wan2.2-T2V-A14B", "t", 16, 48),
    "a14i": ("Wan 2.2 · I2V A14B", "Wan-AI/Wan2.2-I2V-A14B", "i", 16, 48),
    "wan14t": ("Wan 2.1 · T2V 14B", "Wan-AI/Wan2.1-T2V-14B", "t", 16, 24),
    "wan14i": ("Wan 2.1 · I2V 14B", "Wan-AI/Wan2.1-I2V-14B-720P", "i", 16, 24),
    "ltxt": ("LTX 2.5 · Distilled", "ltx-2.5", "t", 24, 32),
    "ltxi": ("LTX 2.5 · Dev", "ltx-2.5", "i", 24, 32),
}
ROOT = Path(__file__).resolve().parents[1]
_lock = threading.Lock()
_tasks = {}
_verified = {}


def location(key):
    base = Path(os.getenv("SSUI_MODEL_DIR", "models")).expanduser().resolve()
    if key in ("wan22", "a14t", "a14i"):
        base = Path(os.getenv("SSUI_WAN_MODEL_ROOT", base))
    override = {"wan21": "SSUI_WAN21_MODEL_DIR", "cog2": "SSUI_COGVIDEO2B_MODEL_DIR",
                "h3": "SSUI_H3_NF4_MODEL_ROOT", "ltxt": "SSUI_LTX_MODEL_ROOT",
                "ltxi": "SSUI_LTX_MODEL_ROOT"}.get(key)
    if override and os.getenv(override):
        return Path(os.environ[override]).expanduser().resolve()
    if key in ("wan21", "cog2") and os.getenv("TEST_DATA_DIR"):
        existing = Path(os.environ["TEST_DATA_DIR"]) / ("wan21" if key == "wan21" else "cogvideo2b")
        if existing.is_dir():
            return existing.resolve()
    return (base / MODELS[key][1]).resolve()


def plan(key):
    groups = [(key, location(key))]
    if key in ("wan22", "a14t", "a14i"):
        groups.append(("tokenizer", location(key).parent / "Wan2.1-T2V-1.3B"))
    for group, directory in groups:
        for repo, revision, files in FILES[group]:
            for name, (remote, size, digest) in files.items():
                path = directory / name
                if not path.resolve().is_relative_to(directory.resolve()):
                    raise HTTPException(409, "模型子目录指向外部路径")
                yield path, (repo, revision, remote, size, digest)


def signature(path):
    try:
        st = path.stat()
        return st.st_size, st.st_mtime_ns
    except FileNotFoundError:
        return 0, 0


def inventory(key):
    label, _, modes, fps, vram = MODELS[key]
    directory = location(key)
    files = []
    for path, entry in plan(key):
        sig = signature(path)
        cached = _verified.get(path)
        checked = cached and cached[:2] == (sig, entry[4])
        status = "missing" if not sig[0] else "invalid" if sig[0] != entry[3] else "present"
        if checked:
            status = "verified" if cached[2] else "invalid"
        partial = min(signature(Path(str(path) + ".incomplete"))[0], entry[3])
        files.append(dict(name=entry[2], repository=entry[0], path=str(path), size=entry[3],
                          status=status, partial=partial))
    missing = [f for f in files if f["status"] in ("missing", "invalid")]
    parent = next(p for p in (directory, *directory.parents) if p.is_dir())
    issue = ""
    if key == "h3" and not (Path(os.getenv("SSUI_H3_DIFFSYNTH_ROOT", ROOT / ".build/arm64-sources/DiffSynth-Studio")) / "diffsynth").is_dir():
        issue = "需要 DiffSynth-Studio，请配置 SSUI_H3_DIFFSYNTH_ROOT 或运行 yarn install:arm64-models h3"
    if key.startswith("ltx") and not os.getenv("SSUI_LTX_PYTHON") and not Path("ltx-venv").is_dir():
        issue = "需要独立 LTX 环境，请配置 SSUI_LTX_PYTHON"
    if key == "h3" and not issue and not os.getenv("SSUI_H3_PYTHON"):
        site = Path(os.getenv("SSUI_H3_DEPS", ROOT / ".build/arm64-sources/site"))
        from importlib.util import find_spec
        if not (site / "av").is_dir() and find_spec("av") is None:
            issue = "缺少 PyAV，请安装 H3 运行依赖"
    return dict(id=key, label=label, modes=modes, fps=fps, vram=vram, directory=str(directory),
                files=files, size=sum(f["size"] for f in files), ready=not missing,
                remaining=sum(f["size"] - f["partial"] for f in missing),
                free=shutil.disk_usage(parent).free, issue=issue, gated=key.startswith("ltx"),
                task=_tasks.get(key, {}).get("state"))


@router.get("/models")
def catalog():
    return [inventory(key) for key in MODELS]


def _run(key, task, verify, source):
    stop = task["stop"]
    started = time.monotonic()
    transferred = 0

    def check():
        if stop.is_set():
            raise InterruptedError()

    try:
        from server import preset_download as downloads

        for i, (path, entry) in enumerate(plan(key)):
            check()
            size = entry[3]
            before = signature(path)
            offset = signature(Path(str(path) + ".incomplete"))[0]
            task["state"] = dict(phase="verifying", name=entry[2], index=i, speed=0)
            if before[0] == size:
                ok = downloads.matches(path, entry, check)
                _verified[path] = (before, entry[4], ok)
                if ok or verify:
                    continue
            if verify:
                continue

            def report(n, host):
                elapsed = max(.1, time.monotonic() - started)
                speed = (transferred + max(0, n - offset)) / elapsed
                task["state"] = dict(phase="downloading", name=entry[2], index=i, host=host,
                                     speed=speed, bytes=n, total=size)

            if Path(str(path) + ".incomplete").is_symlink():
                raise RuntimeError("无法写入链接文件")
            downloads.transfer(entry, path, source, None, check, report)
            transferred += max(0, size - offset)
            _verified[path] = (signature(path), entry[4], True)
        task["state"] = dict(phase="done" if inventory(key)["ready"] else "incomplete")
    except InterruptedError:
        task["state"] = dict(phase="paused")
    except Exception as error:
        task["state"] = dict(phase="error", error=str(error)[:500])


_pending = []
_active = None


def _advance():
    # Called with _lock held. Recheck disk space when a queued job starts.
    global _active
    _active = None
    while _pending:
        key = _pending.pop(0)
        task = _tasks[key]
        task["state"] = dict(phase="verifying")
        _active = key
        task["worker"].start()
        break


def _process(key, task, verify, source):
    try:
        item = inventory(key)
        if not verify and item["free"] < item["remaining"]:
            raise RuntimeError("磁盘空间不足")
        _run(key, task, verify, source)
    except Exception as error:
        task["state"] = dict(phase="error", error=str(error)[:500])
    finally:
        with _lock:
            _advance()


@router.post("/models/{key}/{action}")
def manage(key: str, action: Literal["download", "pause", "verify"], source: Literal["global", "cn"] = "global"):
    if key not in MODELS:
        raise HTTPException(404)
    with _lock:
        task = _tasks.get(key)
        if action == "pause":
            if task:
                task["stop"].set()
                if key in _pending:
                    _pending.remove(key)
                    task["state"] = dict(phase="paused")
            return True
        if key == _active or key in _pending:
            raise HTTPException(409, "该模型已在队列中")
        item = inventory(key)
        if action == "download":
            if item["gated"]:
                raise HTTPException(403, "请在模型页面获得授权并手动放置文件")
            if item["free"] < item["remaining"]:
                raise HTTPException(409, "磁盘空间不足")
        task = dict(stop=threading.Event(), state=dict(phase="queued"))
        worker = threading.Thread(target=_process, args=(key, task, action == "verify", source), daemon=True)
        task["worker"] = worker
        _tasks[key] = task
        _pending.append(key)
        if _active is None:
            _advance()
    return True
