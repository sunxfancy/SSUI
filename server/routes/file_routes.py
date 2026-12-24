import os
from pathlib import Path
from uuid import uuid4
from backend.code_trust import INSTALL, project_roots

from server.local_access import check_workflow_client
from fastapi import APIRouter, Depends, Body, File, Request, UploadFile, HTTPException
from fastapi.responses import FileResponse, JSONResponse

from ss_executor.project import search_project_root
from server.models import TextSaveResult, UploadResult
from server.text_file_service import read_text, save_text, FileConflictError

router = APIRouter(dependencies=[Depends(check_workflow_client)])

EXT_NAME_MAP = {
    "image": ("png", "jpg", "jpeg", "bmp"),
    "video": ("mp4", "avi", "mov", "mkv"),
    "audio": ("mp3", "wav", "m4a", "ogg"),
    "3dmodel": ("obj", "fbx", "glb", "gltf"),
    "script": ("py",),
    "canvas": ("canvas",),
}


@router.get("/file/root_path")
async def root_path(script_path: str):
    return search_project_root(script_path)


@router.get("/files/{file_type}")
async def files(file_type: str, script_path: str):
    project_root = search_project_root(script_path)
    if project_root is None:
        return {"error": "Project root not found"}

    # TODO: 也许对于日后大目录来说，需要考虑性能问题，但我决定遇到了再说
    result_files = []
    for root, dirs, filenames in os.walk(project_root):
        for filename in filenames:
            if filename.endswith(EXT_NAME_MAP[file_type]):
                result_files.append(os.path.join(root, filename))
    return result_files


@router.post("/files/upload", response_model=UploadResult)
async def upload_file(script_path: str, file: UploadFile = File(...)):
    project_root = search_project_root(script_path)
    if project_root is None:
        return {"error": "Project root not found"}

    name = file.filename or ""
    if (not name or any(c in name for c in "/\\:") or
            Path(name).suffix.lower() not in {
                ".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif", ".tif", ".tiff",
                ".mp4", ".avi", ".mov", ".mkv", ".webm", ".mp3", ".wav", ".m4a",
                ".ogg", ".flac", ".obj", ".fbx", ".glb", ".gltf", ".stl", ".ply",
                ".apx", ".apxa", ".pxl", ".bvh",
            }):
        raise HTTPException(400, "Expected a media filename without directory components")
    input_dir = Path(project_root).resolve() / "input"
    if input_dir.resolve() != input_dir or (input_dir / name).resolve().parent != input_dir:
        raise HTTPException(403, "Upload path escapes project input directory")
    if not os.path.exists(input_dir):
        os.makedirs(input_dir)

    if (input_dir / name).exists():
        name = f"{uuid4().hex}-{name}"
    file_path = str(input_dir / name)
    try:
        contents = await file.read()
        with open(file_path, "xb") as f:
            f.write(contents)
        return {"success": True, "path": file_path}
    except Exception as e:
        return {"error": str(e)}


@router.get("/file/text")
async def text_file(path: str):
    try:
        return JSONResponse(read_text(path), headers={"Cache-Control": "no-store"})
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="File not found")
    except (OSError, UnicodeError) as error:
        raise HTTPException(status_code=400, detail=str(error))


@router.post("/files/upload_json", response_model=TextSaveResult)
async def file_upload_json(
    path: str = Body(..., embed=True),
    content: str = Body(..., embed=True),
    expected_version: str | None = Body(None, embed=True),
):
    target = Path(path).resolve()
    if target.is_relative_to(INSTALL / "extensions") or (
        any(target.is_relative_to(root) for root in project_roots())
        and not expected_version
    ):
        raise HTTPException(403, "Extensions are read-only and trusted workflow edits require the current file version.")
    try:
        return save_text(str(target), content, expected_version)
    except FileConflictError as error:
        raise HTTPException(status_code=409, detail=str(error))
    except (OSError, UnicodeError) as error:
        raise HTTPException(status_code=400, detail=str(error))


@router.get("/file")
async def file(path: str):
    print("access file: ", path)
    if os.path.exists(path):
        headers = {"Cache-Control": "no-store", "Content-Security-Policy": "sandbox",
                   "X-Content-Type-Options": "nosniff"}
        if path.endswith(".png"):
            return FileResponse(path, media_type="image/png", headers=headers)
        elif path.endswith(".jpg") or path.endswith(".jpeg"):
            return FileResponse(path, media_type="image/jpeg", headers=headers)
        elif path.endswith(".json"):
            return FileResponse(path, media_type="application/json", headers=headers)
        else:
            return FileResponse(path, headers=headers)
    return None

@router.get("/api/controlnet/preview")
def controlnet_preview(path: str, preprocess: str, script_path: str):
    from io import BytesIO
    from pathlib import Path
    from fastapi.responses import Response
    from backend.control_image import control_image

    root = search_project_root(script_path)
    source = Path(path).resolve()
    if not root or not source.is_relative_to((Path(root) / "input").resolve()):
        raise HTTPException(status_code=400, detail="Select a project input image")
    try:
        image = control_image(source, preprocess)
        image.thumbnail((768, 768))
        buffer = BytesIO()
        image.save(buffer, format="PNG")
        return Response(buffer.getvalue(), media_type="image/png", headers={"Cache-Control": "no-store"})
    except (OSError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
