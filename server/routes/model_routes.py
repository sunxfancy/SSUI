import json
import os
import uuid
from typing import Optional

import httpx
from fastapi import APIRouter, Body, Request
from pydantic import BaseModel
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from starlette.background import BackgroundTask

from server.studio import router as studio_router
from server.video_studio import router as video_router

router = APIRouter()
router.include_router(studio_router)
router.include_router(video_router)


@router.get("/api/model")
async def model(request: Request, model_path: str):
    model_path = os.path.normpath(model_path)
    meta_path = model_path + ".meta"
    data = json.load(open(meta_path, "r"))
    data["path"] = model_path
    return data


class AdapterMetadata(BaseModel):
    preview: Optional[str]
    triggers: list[str]
    tags: list[str]
    rank: Optional[str]
    steps: Optional[str]
    title: Optional[str]
    base: Optional[str]


@router.get("/api/adapter-info", response_model=AdapterMetadata)
def adapter_metadata(request: Request, path: str):
    from fastapi import HTTPException
    from server.adapter_info import adapter_info, available_adapters
    for item in available_adapters(request.app.state.config_service.get_installed_models()):
        if item.path == path:
            return adapter_info(item.path)
    raise HTTPException(404, "Unknown installed LoRA")


@router.get("/api/available_models")
def available_models(request: Request):
    from server.adapter_info import available_adapters
    return available_adapters(request.app.state.config_service.get_installed_models())


@router.post("/api/hf_download/{client_id}")
async def hf_download(
    request: Request,
    client_id: str,
    repo_id: str = Body(..., embed=True),
    local_dir: Optional[str] = Body(None, embed=True),
):
    request_uuid = str(uuid.uuid4())
    if local_dir is None:
        local_dir = os.path.join(
            request.app.state.resources_dir, "hf_models", repo_id
        )
    if request.app.state.use_model_filesystem:
        os.makedirs(local_dir, exist_ok=True)

    model_service = request.app.state.model_service
    websocket_service = request.app.state.websocket_service

    def hf_callback(cid, rid, name, data):
        websocket_service.send_callback(cid, rid, {name: data})

    return JSONResponse(
        content=jsonable_encoder(
            {
                "type": "start",
                "request_uuid": request_uuid,
                "callbacks": ["download_progress"],
            }
        ),
        background=BackgroundTask(
            model_service.hf_download,
            repo_id=repo_id,
            local_dir=local_dir,
            client_id=client_id,
            request_uuid=request_uuid,
            callback=hf_callback,
            finish_callback=websocket_service.send_finish,
        ),
    )


@router.get("/api/civitai/models")
async def civitai_models(
    request: Request,
    query: str = "",
    type: str = "",
    page: int = 1,
    limit: int = 50,
):
    """Civitai 模型搜索代理：避免浏览器端 CORS，服务端透传 Civitai API。"""
    params: dict = {"page": page, "limit": min(limit, 100)}
    if query:
        params["query"] = query
    if type:
        params["types"] = type
    ui_config = request.app.state.config_service.get_config().get("ui", {})
    token = ui_config.get("civitai_token", "").strip()
    headers = {"Authorization": f"Bearer {token}"} if token else None
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.get(
                "https://civitai.com/api/v1/models",
                params=params,
                headers=headers,
            )
            if resp.status_code != 200:
                return JSONResponse(
                    {"error": f"Civitai API error: {resp.status_code}"},
                    status_code=502,
                )
            return resp.json()
    except Exception as e:
        return JSONResponse({"error": f"Civitai API request failed: {e}"}, status_code=502)


@router.get("/api/hf/models/{repo_id:path}")
async def hf_model(repo_id: str):
    """HuggingFace 单仓库信息（用于“添加仓库”）。"""
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.get(f"https://huggingface.co/api/models/{repo_id}")
            if resp.status_code != 200:
                return JSONResponse(
                    {"error": f"HuggingFace API error: {resp.status_code}"},
                    status_code=502,
                )
            return resp.json()
    except Exception as e:
        return JSONResponse({"error": f"HuggingFace API request failed: {e}"}, status_code=502)


@router.get("/api/hf/models")
async def hf_models(search: str = "", limit: int = 50):
    """HuggingFace 模型搜索代理：避免浏览器端 CORS。"""
    params: dict = {
        "search": search,
        "limit": min(limit, 100),
        "sort": "downloads",
        "direction": -1,
        "full": "full",
    }
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.get("https://huggingface.co/api/models", params=params)
            if resp.status_code != 200:
                return JSONResponse(
                    {"error": f"HuggingFace API error: {resp.status_code}"},
                    status_code=502,
                )
            return resp.json()
    except Exception as e:
        return JSONResponse({"error": f"HuggingFace API request failed: {e}"}, status_code=502)


# 团队预制的 Flux 模型下载包配图（来自原 PresetModels 设计）
FLUX_PRESET_IMAGE_URL = (
    "https://image.civitai.com/xG1nkqKTMzGDvpLrqFT7WA/f905bc28-9db6-4f83-85ae-93c94718881d/anim=false,width=450/NfX8MYg-_nTv_PpQBNJSr.jpeg"
)

PRESET_IMAGE_URLS = {
    "FLUX Schnell (Quantized)": FLUX_PRESET_IMAGE_URL,
    "FLUX.2 Klein 4B": FLUX_PRESET_IMAGE_URL,
}


def _collect_starter_members(model) -> list:
    """递归收集模型及其所有依赖（含依赖的依赖），按 source 去重。"""
    seen: set = set()
    members: list = []

    def visit(current):
        source = getattr(current, "source", None)
        if source in seen:
            return
        seen.add(source)
        members.append(current)
        for dep in list(getattr(current, "dependencies", None) or []):
            visit(dep)

    visit(model)
    return members


def _starter_to_preset_group(model) -> dict:
    """把一个 starter model（含全部依赖）展开为一组预设模型。

    模型组 = 主模型 + 其依赖的辅助模型（如 Flux 的 CLIP/T5/VAE），
    一组下载完即可直接出图。
    """
    base = getattr(model, "base", "")
    model_type = getattr(model, "type", "")
    members = _collect_starter_members(model)
    member_items = []
    for member in members:
        m_base = getattr(member, "base", "")
        m_type = getattr(member, "type", "")
        member_items.append(
            {
                "name": member.name,
                "source": member.source,
                "type": m_type.value if hasattr(m_type, "value") else str(m_type),
                "base": m_base.value if hasattr(m_base, "value") else str(m_base),
                "description": member.description,
            }
        )
    return {
        "id": model.name.lower().replace(" ", "-").replace("(", "").replace(")", ""),
        "name": model.name,
        "base": base.value if hasattr(base, "value") else str(base),
        "type": model_type.value if hasattr(model_type, "value") else str(model_type),
        "source": model.source,
        "description": model.description,
        "size": model.description,
        "imageUrl": PRESET_IMAGE_URLS.get(model.name, ""),
        "models": member_items,
    }


@router.get("/api/preset_models")
async def preset_models(request: Request = None):
    """返回精选的预设模型组列表（每组含主模型与配套依赖）。"""
    from backend.model_manager import starter_models

    # FLUX.2 是新的统一生成/编辑入口；保留原团队预制 FLUX.1 模型包和配图。
    flux2_group = _starter_to_preset_group(starter_models.flux2_klein_4b)
    flux2_group["id"] = "001-flux2-klein-preset"
    flux2_group["name"] = "FLUX.2 Klein 4B"
    flux2_group["imageUrl"] = FLUX_PRESET_IMAGE_URL

    flux_group = _starter_to_preset_group(starter_models.flux_schnell_quantized)
    flux_group["id"] = "002-flux-preset"
    flux_group["name"] = "Flux Model Preset"
    flux_group["imageUrl"] = FLUX_PRESET_IMAGE_URL
    items = [flux2_group, flux_group]

    preset_names = [
        "cyberrealistic_sd1",
        "rev_animated_sd1",
        "dreamshaper_8_sd1",
        "deliberate_sd1",
        "juggernaut_sdxl",
        "dreamshaper_sdxl",
        "flux_dev_quantized",
    ]
    for name in preset_names:
        model = getattr(starter_models, name, None)
        if model is not None:
            items.append(_starter_to_preset_group(model))
    from server.preset_download import destination, model_root, plan
    root = model_root(request.app.state.resources_dir) if request is not None else None
    for item in items:
        files = plan(item)
        item["bytes"] = sum(entry[3] for entry in files)
        item["fileCount"] = len(files)
        if root is not None:
            item["localCount"] = 0
            for entry in files:
                try:
                    if destination(root, entry).stat().st_size == entry[3]:
                        item["localCount"] += 1
                except OSError:
                    pass
    return {"items": items, "directory": str(root / "presets") if root is not None else None}


@router.post("/api/preset_download/{client_id}")
async def preset_download(
    request: Request,
    client_id: str,
    name: str = Body(..., embed=True),
    source: str = Body(..., embed=True),
    base: str = Body("", embed=True),
):
    """下载预设模型：HTTP(S) 直链用 download_file，HuggingFace 仓库用 hf_download。"""
    request_uuid = str(uuid.uuid4())
    resources_dir = request.app.state.resources_dir
    safe_name = "".join(c for c in name if c.isalnum() or c in "._- ").strip() or "model"
    local_dir = os.path.join(resources_dir, "preset_models", safe_name)
    model_service = request.app.state.model_service
    websocket_service = request.app.state.websocket_service

    if source.startswith(("http://", "https://")):
        background_task = BackgroundTask(
            model_service.download_file,
            url=source,
            local_dir=local_dir,
            client_id=client_id,
            request_uuid=request_uuid,
            callback=websocket_service.send_callback,
            finish_callback=websocket_service.send_finish,
        )
    else:
        # HuggingFace 来源：hf_download 的回调约定是 (client_id, request_uuid, name, data)
        def hf_callback(cid: str, rid: str, name: str, data: dict):
            websocket_service.send_callback(cid, rid, {name: data})

        def hf_finish(cid: str, rid: str):
            websocket_service.send_finish(cid, rid)

        if "::" in source:
            # starter model 来源格式：repo::path —— 单文件下载
            hf_repo, hf_path = source.split("::", 1)
            background_task = BackgroundTask(
                model_service.hf_file_download,
                repo_id=hf_repo,
                filename=hf_path,
                local_dir=local_dir,
                client_id=client_id,
                request_uuid=request_uuid,
                callback=hf_callback,
                finish_callback=hf_finish,
            )
        else:
            background_task = BackgroundTask(
                model_service.hf_download,
                repo_id=source,
                local_dir=local_dir,
                client_id=client_id,
                request_uuid=request_uuid,
                callback=hf_callback,
                finish_callback=hf_finish,
            )

    return JSONResponse(
        content=jsonable_encoder(
            {
                "type": "start",
                "request_uuid": request_uuid,
                "callbacks": ["download_progress", "download_error"],
            }
        ),
        background=background_task,
    )


@router.get("/api/modelscope/models")
async def modelscope_models(search: str = "", limit: int = 50):
    from server.modelscope import fetch_models
    try:
        return await fetch_models(search=search, limit=limit)
    except Exception as exc:
        return JSONResponse({"error": f"ModelScope: {exc}"}, status_code=502)


@router.get("/api/modelscope/models/{repo_id:path}")
async def modelscope_model(repo_id: str):
    from server.modelscope import fetch_models
    try:
        return await fetch_models(repo_id=repo_id)
    except ValueError as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)
    except Exception as exc:
        return JSONResponse({"error": f"ModelScope: {exc}"}, status_code=502)


@router.post("/api/preset_models/speed-test")
def preset_speed_test():
    """Measure three preset sources with a bounded 100 MB sample per source."""
    from server.preset_download import speed_test
    results = speed_test()
    if results is None:
        return JSONResponse({"error": "Speed test already running"}, status_code=409)
    return {"items": results}
