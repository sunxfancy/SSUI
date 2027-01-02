from typing import Any, Dict
from uuid import UUID

from server.local_access import check_workflow_client
from fastapi import APIRouter, Depends, Request

from ss_executor.project import search_project_root
from server.models import DynamicResult, ScriptMeta

router = APIRouter(dependencies=[Depends(check_workflow_client)])


@router.post("/api/flow/compile")
async def compile_flow(request: Request, flow_path: str):
    return request.app.state.script_service.compile_flow(flow_path)


@router.get("/api/flow/operators")
async def flow_operators(request: Request, flow_path: str):
    return request.app.state.script_service.get_flow_operators(flow_path)


@router.get("/api/version")
async def version(request: Request):
    return request.app.state.script_service.get_torch_version()


@router.get("/api/device")
async def device(request: Request):
    return request.app.state.script_service.get_device_info()


@router.get("/api/script", response_model=ScriptMeta)
async def script(request: Request, script_path: str):
    result: Dict[str, Any] = {}
    result["functions"] = request.app.state.script_service.get_script_functions(
        script_path
    )
    result["root_path"] = search_project_root(script_path)
    return result


@router.post("/api/prepare", response_model=DynamicResult)
async def prepare(request: Request, script_path: str, callable: str):
    return await request.app.state.script_service.prepare_script(
        script_path, callable
    )


@router.post("/api/execute", response_model=DynamicResult)
async def execute(
    request: Request,
    script_path: str,
    callable: str,
    params: Dict[str, Any],
    details: Dict[str, Any],
):
    # The synchronous response arrives too late to identify a queued request.
    task_id = request.headers.get("X-SSUI-Task-Id")
    if task_id is not None:
        try:
            parsed = UUID(task_id)
            if parsed.version != 4 or str(parsed) != task_id:
                raise ValueError
        except ValueError:
            return {"error": "X-SSUI-Task-Id must be a canonical UUID v4"}
    return await request.app.state.script_service.execute_script(
        script_path, callable, params, details, task_id=task_id
    )
