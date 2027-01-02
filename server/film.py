"""Shared Film Studio project library. Each write checks the current lease."""
import json
import hashlib
import re
import tempfile
import os
import secrets
import sqlite3
import time
from contextlib import contextmanager, closing
from pathlib import Path

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parents[1]
TTL = 45


def fingerprint(session):
    return hashlib.sha256(session.encode()).hexdigest()


class Change(BaseModel):
    session: str = Field(min_length=32, max_length=64)
    epoch: int = 0
    rev: int = 0
    key: str = ""
    data: dict | None = None
    candidate: str = ""


def validate(data):
    if not data or data.get("format") != 1 or not isinstance(data.get("name"), str):
        raise HTTPException(422, "工程格式不支持")
    if len(json.dumps(data)) > 4_000_000:
        raise HTTPException(413, "工程描述过大")


def mount_film(app, directory=None):
    base = Path(directory or os.getenv("SSUI_FILM_ROOT", ROOT / "output" / "film"))

    def access(request: Request, x_film_token: str = Header("")):
        token = os.getenv("SSUI_FILM_TOKEN", "")
        if token:
            if not secrets.compare_digest(token.encode(), x_film_token.encode()):
                raise HTTPException(401, "请输入主机访问码")
        elif not request.client or request.client.host not in ("127.0.0.1", "::1", "testclient"):
            raise HTTPException(403, "远程访问请先配置 SSUI_FILM_TOKEN")
        origin = request.headers.get("origin")
        if origin and origin != str(request.base_url).rstrip("/"):
            raise HTTPException(403, "请从同一主机打开工作区")
        if request.headers.get("sec-fetch-site") == "cross-site":
            raise HTTPException(403, "不允许跨站请求")

    api = APIRouter(prefix="/api/film", dependencies=[Depends(access)])

    @contextmanager
    def transaction():
        base.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(base / "library.db")) as db, db:
            db.row_factory = sqlite3.Row
            db.execute("""CREATE TABLE IF NOT EXISTS films (
                id TEXT PRIMARY KEY, data TEXT, rev INTEGER DEFAULT 1,
                owner TEXT DEFAULT '', expires REAL DEFAULT 0, epoch INTEGER DEFAULT 0,
                waiting TEXT DEFAULT '', last_key TEXT DEFAULT '')""")
            db.execute("BEGIN IMMEDIATE")
            yield db

    def read(db, pid):
        row = db.execute("SELECT * FROM films WHERE id=?", (pid,)).fetchone()
        if not row:
            raise HTTPException(404, "找不到工程")
        return dict(row)

    @api.get("")
    def library():
        with transaction() as db:
            return [dict(id=r[0], name=json.loads(r[1])["name"]) for r in
                    db.execute("SELECT id,data FROM films ORDER BY rowid DESC")]

    @api.post("")
    def create(body: Change):
        validate(body.data)
        pid = secrets.token_hex(16)
        with transaction() as db:
            db.execute("INSERT INTO films(id,data) VALUES (?,?)", (pid, json.dumps(body.data)))
        return {"id": pid}

    def media_path(key):
        if not re.fullmatch("[0-9a-f]{64}", key):
            raise HTTPException(422, "素材 ID 无效")
        return base / "assets" / key

    def publish(tmp):
        tmp.seek(0)
        digest = hashlib.sha256()
        for chunk in iter(lambda: tmp.read(1024 * 1024), b""):
            digest.update(chunk)
        key = digest.hexdigest()
        tmp.close()
        # Identical media can already be open for playback on Windows.
        target = media_path(key)
        if not target.exists():
            os.replace(tmp.name, target)
        return key

    def check_writer(pid, session, epoch):
        with transaction() as db:
            p = read(db, pid)
            if p["owner"] != session or p["epoch"] != epoch or p["expires"] <= time.time():
                raise HTTPException(409, "请先取得编辑权")

    @api.get("/media/{key}")
    def media(key: str):
        path = media_path(key)
        if not path.is_file():
            raise HTTPException(404, "素材缺失")
        return FileResponse(path, media_type="application/octet-stream",
                            headers={"X-Content-Type-Options": "nosniff"})

    @api.put("/{pid}/media")
    async def upload(pid: str, request: Request, session: str = Header(), epoch: int = Header()):
        check_writer(pid, session, epoch)
        (base / "assets").mkdir(exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=base, delete=False) as tmp:
            try:
                async for chunk in request.stream():
                    if tmp.tell() + len(chunk) > 512 * 1024 * 1024:
                        raise HTTPException(413, "单个素材上限 512 MiB")
                    tmp.write(chunk)
                check_writer(pid, session, epoch)
                return {"asset": publish(tmp)}
            finally:
                tmp.close()
                Path(tmp.name).unlink(missing_ok=True)

    from server.film_jobs import register_jobs
    register_jobs(api, base, transaction, check_writer, publish)
    from server.film_export import register_export
    register_export(api, check_writer)

    @api.post("/{pid}/{action}")
    def change(pid: str, action: str, body: Change):
        with transaction() as db:
            p = read(db, pid)
            now = time.time()
            me = body.session
            active = p["expires"] > now
            owns = active and p["owner"] == me
            if action == "open" and not active:
                p.update(owner=me, epoch=p["epoch"] + 1, waiting="", expires=now + TTL)
            elif action == "ask" and not owns:
                p.update(waiting=me)
            elif action in ("open", "poll"):
                if owns and (action == "open" or body.epoch == p["epoch"]):
                    p.update(expires=now + TTL)
            elif not owns or p["epoch"] != body.epoch:
                raise HTTPException(409, "编辑权已变更，草稿可另存")
            elif action == "save":
                if not body.key or body.key != p["last_key"]:
                    if p["rev"] != body.rev:
                        raise HTTPException(409, "版本已变更，请另存副本")
                    validate(body.data)
                    p.update(data=json.dumps(body.data), rev=p["rev"] + 1, last_key=body.key)
            elif action in ("grant", "deny"):
                if not p["waiting"] or fingerprint(p["waiting"]) != body.candidate:
                    raise HTTPException(409, "请求已变化")
                if action == "grant":
                    p.update(owner=p["waiting"], epoch=p["epoch"] + 1, expires=now + TTL)
                p.update(waiting="")
            elif action == "release":
                p.update(owner="", waiting="", expires=0)
            else:
                raise HTTPException(400, "未知操作")
            db.execute("""UPDATE films SET data=:data, rev=:rev, owner=:owner,
                expires=:expires, epoch=:epoch, waiting=:waiting,last_key=:last_key
                WHERE id=:id""", p)
            edit = p["owner"] == me and p["expires"] > now
            # Never disclose another session's write credential.
            return dict(edit=edit, free=p["expires"] <= now, epoch=p["epoch"], rev=p["rev"],
                        pending=bool(p["waiting"]) and edit,
                        candidate=fingerprint(p["waiting"]) if edit and p["waiting"] else "",
                        data=json.loads(p["data"]) if action == "open" or body.rev != p["rev"] else None)

    app.include_router(api)
    app.mount("/film_studio", StaticFiles(directory=ROOT / "frontend/film_studio/dist",
                                          html=True, check_dir=False), name="film_studio")
