"""Film jobs use the installed SSUI executor and fixed, host-owned workflows."""
import json
import asyncio
import math
import os
import shutil
import tempfile
from pathlib import Path
from typing import Literal

from fastapi import BackgroundTasks, HTTPException, Request
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parents[1]


def vace_available():
    root = os.getenv("SSUI_WAN_VACE_DIR")
    return bool(root and (Path(root) / "diffusion_pytorch_model.safetensors").is_file())


class Guidance(BaseModel):
    asset: str = Field(pattern="^[0-9a-f]{64}$")
    mode: Literal["depth", "pose", "both", "previs", "cinema"]
    reference: str | None = Field(default=None, pattern="^[0-9a-f]{64}$")
    strength: float = Field(ge=0.05, le=1.5)
    pose_weight: float = Field(default=0.5, ge=0, le=1)
    redraw: float = Field(default=1.0, ge=0.05, le=1)


class Job(BaseModel):
    key: str = Field(pattern="^[0-9a-f]{40}$")
    session: str
    epoch: int
    kind: Literal["wan", "director"]
    prompt: str = Field(min_length=1, max_length=8000)
    snapshot: dict
    guidance: Guidance | None = None
    seed: int | None = Field(default=None, ge=0, le=2147483647)
    preset: Literal["draft", "standard", "production"] = "production"


def parameters(job, base=None):
    if job.guidance and (job.kind != "wan" or not os.getenv("SSUI_WAN21_MODEL_DIR")):
        raise ValueError("控制输入需要 Wan 2.1 1.3B")
    if job.kind == "director":
        model = os.environ.get("SSUI_FILM_LLM", "")
        if not model or not Path(model).is_dir():
            raise ValueError("请在主机设置 SSUI_FILM_LLM 指向本地文本模型")
        params = {"prompt": job.prompt, "history": [], "system_prompt": "You are a film editor. Follow the requested ordering. Output only a flat JSON array of integer shot IDs. No prose.",
                  "model": {"function": "ssui_llm.Text.TextModel.load",
                            "params": {"model_path": model, "local_files_only": True}}}
        if job.snapshot.get("mode") == "opening":
            params["system_prompt"] = "Identify the requested opening shot number. Return a JSON array containing only that one integer. Example: Move shot 5 to the front -> [5]."
        return ("basic/workflow-text-chat.py", "chat", params,
                {"Chat": {"temperature": 0, "top_p": 1, "max_new_tokens": 256}})

    def prompt(text):
        return {"function": "ssui.base.Prompt.create", "params": {"text": text}}

    if os.getenv("SSUI_WAN21_MODEL_DIR"):
        snap = job.snapshot
        clip = snap["sequence"]["clips"][snap["index"]]
        seconds = (clip["end"] - clip["start"]) / 24
        frames = max(5, 1 + 4 * math.ceil((seconds * 8 - 1) / 4))
        if not 0 < seconds or frames > 81:
            raise ValueError("镜头长度超出 Wan 可用范围，请先切分")
        draft = job.preset == "draft"
        fn = "txt2vid_wan21_13b"
        params = {"prompt": prompt(job.prompt), "negative_prompt": prompt("blurry, distorted, text, watermark")}
        if job.guidance:
            control = job.guidance
            if control.mode != "previs" and not vace_available():
                raise ValueError("请在主机配置 SSUI_WAN_VACE_DIR")
            if control.mode == "previs" and control.strength >= 1:
                raise ValueError("预演视频重绘强度须小于 1")
            path = base / "assets" / control.asset
            if not path.is_file():
                raise ValueError("缺少控制素材")
            fn = "controlled_wan21"
            params.update(guide=str(path.resolve()), start=clip["start"], end=clip["end"],
                          **control.model_dump(exclude={"asset","reference"}))
            if control.mode == "cinema":
                if not control.reference or control.redraw != 1:
                    raise ValueError("写实模式需要角色参考图且不使用预演 RGB")
                reference = base / "assets" / control.reference
                if not reference.is_file() or reference.stat().st_size > 16 * 1024**2:
                    raise ValueError("角色参考图缺失或超过 16 MiB")
                params["reference"] = str(reference.resolve())
                params["negative_prompt"] = prompt("3d render, cartoon, animation, mannequin, toy, plastic skin, "
                                                   "CGI, game graphics, extra limbs, distorted hands, blurry, text, watermark")
        return ("advance/workflow-video-wan21.py", fn, params,
                {"Generate Video": {"width": 384 if draft else 512 if job.preset=="standard" else 768, "height": 224 if draft else 288 if job.preset=="standard" else 432,
                                    "num_frames": frames, "seed": job.seed if job.seed is not None else int(job.key[:7], 16),
                                    "tiled": False, "num_inference_steps": 18 if draft else 30,
                                    "cfg_scale": 5.0}})

    return ("advance/workflow-video-local.py", "txt2vid_wan2",
            {"prompt": prompt(job.prompt), "negative_prompt": prompt("")},
            {"Wan2T2VModel Options": {"cpu_offload": True, "quantization": "none"},
             "Generate Video": {"width": 832, "height": 480, "num_frames": 81,
                                "seed": int(job.key[:7], 16), "tiled": True,
                                "num_inference_steps": 30, "cfg_scale": 5.0}})


def register_jobs(api, base, transaction, check_writer, publish):
    queue = asyncio.Lock()
    active = set()

    @api.get("/capabilities")
    def capabilities():
        local = bool(os.getenv("SSUI_WAN21_MODEL_DIR"))
        return {"model": "Wan 2.1 1.3B" if local else "Wan 2.1 14B",
                "inputs": ["text"] + (["previs"] if local else []) +
                          (["pose", "depth", "both", "cinema"] if local and vace_available() else []),
                "draft": local,
                "director": bool(os.getenv("SSUI_FILM_LLM"))}

    def init(db):
        db.execute("""CREATE TABLE IF NOT EXISTS jobs
                    (pid TEXT, key TEXT, state TEXT, spec TEXT, result TEXT,
                     PRIMARY KEY(pid,key))""")

    async def enqueue(service, pid, job):
        try:
            async with queue:
                await execute(service, pid, job)
        finally:
            active.discard((pid, job.key))

    async def execute(service, pid, job):
        try:
            file, fn, params, details = parameters(job, base)
            path = str(ROOT / "examples" / file)
            prepared = await service.prepare_script(path, fn)
            if isinstance(prepared, dict) and prepared.get("error"):
                raise ValueError(prepared["error"])
            result = await service.execute_script(path, fn, params, details)
            if isinstance(result, dict) and "error" in result:
                raise ValueError(result["error"])
            first = result[0] if isinstance(result, (list, tuple)) else result
            if job.kind == "wan":
                if first.get("type") != "video":
                    raise ValueError("未返回视频")
                (base / "assets").mkdir(exist_ok=True)
                with open(first["path"], "rb") as src, tempfile.NamedTemporaryFile(dir=base, delete=False) as tmp:
                    try:
                        shutil.copyfileobj(src, tmp)
                        value = publish(tmp)
                    finally:
                        tmp.close()
                        Path(tmp.name).unlink(missing_ok=True)
            else:
                value = str(first)
            state = "done"
        except Exception as exc:
            value, state = str(exc)[:500], "failed"
        with transaction() as db:
            db.execute("UPDATE jobs SET state=?,result=? WHERE pid=? AND key=?", (state, value, pid, job.key))

    @api.post("/{pid}/jobs")
    def submit(pid: str, job: Job, request: Request, tasks: BackgroundTasks):
        check_writer(pid, job.session, job.epoch)
        service = getattr(request.app.state, "script_service", None)
        if not service:
            raise HTTPException(503, "执行器未连接")
        if job.guidance or (job.kind=="wan" and os.getenv("SSUI_WAN21_MODEL_DIR")):
            try:
                parameters(job, base)
            except ValueError as exc:
                raise HTTPException(422, str(exc)) from exc
            except (KeyError, IndexError, TypeError, OverflowError) as exc:
                raise HTTPException(422, "请输入有效的镜头与源区间") from exc
        with transaction() as db:
            init(db)
            spec = job.model_dump_json(exclude={"session", "epoch"})
            if db.execute("INSERT OR IGNORE INTO jobs VALUES(?,?,'running',?,'')",
                          (pid, job.key, spec)).rowcount:
                active.add((pid,job.key))
                tasks.add_task(enqueue, service, pid, job)
            elif db.execute("SELECT spec FROM jobs WHERE pid=? AND key=?", (pid,job.key)).fetchone()[0]!=spec:
                raise HTTPException(409,"任务 ID 已用于另一组输入")
        return {"key": job.key}

    @api.get("/{pid}/jobs")
    def list_jobs(pid: str):
        with transaction() as db:
            init(db)
            jobs=[]
            for row in db.execute("SELECT * FROM jobs WHERE pid=? ORDER BY rowid DESC", (pid,)):
                unknown=row["state"]=="running" and (pid,row["key"]) not in active
                jobs.append(dict(**json.loads(row["spec"]),state="unknown" if unknown else row["state"],
                                 result="状态未知，请核实原任务后再提交" if unknown else row["result"]))
            return jobs
