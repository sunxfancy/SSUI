"""Opt-in real-model run through the Film API and SSUI's sandbox executor."""
import asyncio
import json
import os
import secrets
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "output/film-real"
sys.path[:0] = [str(ROOT / "extensions" / folder) for folder in ("Video", "LLM")]
from fastapi import FastAPI
from fastapi.testclient import TestClient
from server.film import mount_film
from server.script_service import ScriptService
from ss_executor.__main__ import Executor
from backend.util.devices import TorchDevice


class LocalScheduler:
    async def run_task(self, task):
        return await asyncio.to_thread(Executor()._execute_task, task)


def main():
    if not os.getenv("SSUI_WAN21_MODEL_DIR"):
        raise RuntimeError("Set SSUI_WAN21_MODEL_DIR")
    TorchDevice.config.device = os.getenv("SSUI_FILM_DEVICE", "cuda")
    OUT.mkdir(parents=True, exist_ok=True)
    app = FastAPI()
    app.state.script_service = ScriptService(LocalScheduler())
    mount_film(app, OUT / "library")
    client = TestClient(app, headers={"X-Film-Token":os.getenv("SSUI_FILM_TOKEN","")})
    data = json.loads(subprocess.check_output(["node","--input-type=module","-e",
        "import {sample} from './packages/film-engine/index.js';console.log(JSON.stringify(sample()))"]))
    data["name"] = "戒指 · Wan"
    sid = secrets.token_hex(20)
    pid = client.post("/api/film", json=dict(session=sid,data=data)).json()["id"]
    base = f"/api/film/{pid}"
    sequence = data["sequences"][0]
    prompts = [
        "Wide cinematic shot, a young East Asian man in a dark teal shirt walks slowly into an empty apartment with a wooden table, afternoon sunlight through a window, still camera.",
        "Close up of a young East Asian man with short black hair in a dark teal shirt in a sunlit apartment. His eyes look down slowly, fixed camera, cinema.",
        "Macro close up, a single golden wedding ring on a dark wooden table illuminated by soft sunlight from a window. Slow camera push in. Realistic cinema.",
        "Close up of a young East Asian man with short black hair in a dark teal shirt in a sunlit apartment. His sad eyes close slowly, fixed camera, cinema.",
    ]
    report = []
    instruction = os.getenv("SSUI_FILM_BRIEF","请给这四个分镜排序。镜头表：1 进屋，2 低头，3 戒指，4 面部反应。剪辑要求：以戒指特写开场，然后男人进屋、低头，最后是面部反应。请输出排序后的四个数字。")
    for i, text in enumerate(prompts + [instruction]):
        if "--director-only" in sys.argv and i < 4:
            continue
        kind = "wan" if i < 4 else "director"
        key = f"{144 if i==1 else 141+i:07x}" + secrets.token_hex(17)[:33]
        cache = OUT / f"shot-{i}.json"
        if cache.exists() and i < 4 and "--regenerate" not in sys.argv:
            previous = json.loads(cache.read_text(encoding="utf8"))
            if previous["prompt"]==text and previous.get("preset")=="standard" and (OUT/"library/assets"/previous["result"]).is_file():
                report.append(previous)
                continue
        state = client.post(base+"/open",json=dict(session=sid)).json()
        start = time.monotonic()
        res = client.post(base+"/jobs",json=dict(session=sid,epoch=state["epoch"],kind=kind,
            key=key,prompt=text,preset="standard",snapshot=dict(sequence=sequence,index=i%4)))
        res.raise_for_status()
        job=client.get(base+"/jobs").json()[0]
        job["seconds"]=time.monotonic()-start
        print("RESULT",i,job["state"],job["result"],job["seconds"],flush=True)
        if job["state"]!="done":
            raise RuntimeError(job["result"])
        cache.write_text(json.dumps(job,ensure_ascii=False,indent=2),encoding="utf8")
        report.append(job)
    if len(report)==5:
        (OUT/"report.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf8")


if __name__=="__main__":
    main()
