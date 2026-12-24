"""Local desktop development server. Never import project code or run inference."""
import ast
import asyncio
import json
from pathlib import Path

import uvicorn
from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware

from server.app import create_app
from server.config_service import ConfigService
from server.models import ModelInfo, ScriptFunctionInfo
from server.script_service import ScriptService
from server.task_service import TaskService
from server.websocket_service import WebSocketService

ROOT = Path(__file__).resolve().parents[1]
PREVIEW = ROOT / "tests" / "typical_building_building.png"


def read_workflows(path):
    """Read @workflow signatures without executing imports or function bodies."""
    tree = ast.parse(Path(path).read_text(encoding="utf-8-sig"))
    names = {t: "builtins." + t for t in ("str", "int", "bool", "float", "list", "dict", "tuple")}
    for node in tree.body:
        if isinstance(node, ast.ImportFrom) and node.module:
            for alias in node.names:
                module = "ssui.base" if node.module == "ssui" and alias.name != "workflow" else node.module
                names[alias.asname or alias.name] = f"{module}.{alias.name}"
        elif isinstance(node, ast.Import):
            for alias in node.names:
                if alias.asname:
                    names[alias.asname] = alias.name

    def typename(node):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            return typename(ast.parse(node.value, mode="eval").body)
        if isinstance(node, ast.Subscript):
            args = node.slice.elts if isinstance(node.slice, ast.Tuple) else [node.slice]
            return f"{typename(node.value)}[{', '.join(map(typename, args))}]"
        if isinstance(node, ast.Attribute):
            return f"{typename(node.value)}.{node.attr}"
        name = ast.unparse(node)
        return names.get(name, name)

    functions = {}
    for node in tree.body:
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        if not any(typename(d) in ("workflow", "ssui.workflow", "ssui.annotation.workflow")
                   for d in node.decorator_list):
            continue
        args = [*node.args.posonlyargs, *node.args.args, *node.args.kwonlyargs]
        result = node.returns
        outputs = []
        if isinstance(result, ast.Subscript) and typename(result.value) in ("typing.Tuple", "builtins.tuple"):
            outputs = result.slice.elts if isinstance(result.slice, ast.Tuple) else [result.slice]
        elif result and typename(result) != "None":
            outputs = [result]
        functions[node.name] = ScriptFunctionInfo(
            params={a.arg: typename(a.annotation) if a.annotation else "typing.Any" for a in args},
            returns=list(map(typename, outputs)),
        )
    return functions


class MockScripts(ScriptService):
    def get_script_functions(self, script_path):
        try:
            return read_workflows(self.resolve_script_path(script_path))
        except (OSError, ValueError, SyntaxError) as exc:
            return {"error": str(exc)}

    def get_torch_version(self):
        return "SSUI Mock"

    def get_device_info(self):
        return "cpu"


class MockScheduler:
    def __init__(self, tasks, ws):
        self.task_service = tasks
        self.ws = ws

    async def start(self):
        pass

    async def stop(self):
        pass

    async def run_task(self, task):
        signature = read_workflows(task.script).get(task.callable)
        if signature is None:
            return {"error": "Workflow not found"}
        if task.is_prepare:
            return {"Mock": {"fail": {"controller": "Switch", "args": {}, "default": False}}}

        record = self.task_service.add("generation", f"{task.callable} · {Path(task.script).name}",
                                        {"script": task.script, "callable": task.callable})

        async def update(**changes):
            self.task_service.update(record.id, **changes)
            await self.ws.broadcast({"type": "task_update", "task": record.to_dict()})

        for progress in (0, 25, 50, 75):
            await update(status="processing", progress=progress)
            await asyncio.sleep(0.35)
            if record.status == "cancelled" or not self.task_service.get(record.id):
                return {"error": "模拟任务已取消"}
        if task.details.get("Mock", {}).get("fail"):
            await update(status="failed", error="模拟执行失败")
            return {"error": record.error}

        await update(status="completed", progress=100)
        values = {"ssui.base.Image": {"path": str(PREVIEW)}, "builtins.int": 42,
                  "builtins.float": 0.75, "builtins.bool": True,
                  "builtins.str": json.dumps(task.params, ensure_ascii=False)}
        return [values.get(t, {"mock": t}) for t in signature.returns]


class MockModels:
    candidate = ModelInfo(name="Mock XL 20GB", path="mock://models/demo-xl.safetensors",
                          base_model="sdxl", description="Virtual checkpoint", tags=[])

    def __init__(self, config):
        self.config = config

    async def scan_models(self, scan_dir, client_id, request_uuid, callback, finish_callback):
        installed = {m.path: m for m in self.config.get_installed_models()}
        candidate = self.candidate
        for model in {candidate.path: candidate, **installed}.values():
            callback(client_id, request_uuid, {"model_found": {
                **model.model_dump(), "installed": model.path in installed,
                "type": "checkpoint", "size": "20 GB" if model.path == candidate.path else "4 GB",
            }})
        finish_callback(client_id, request_uuid)

    async def install_model(self, model_path, create_softlink):
        if model_path != self.candidate.path:
            return {"type": "error", "error": "Select an uninstalled mock model"}
        if any(m.path == model_path for m in self.config.get_installed_models()):
            return {"type": "error", "error": "Model already installed"}
        return {"type": "success", **self.candidate.model_dump()}

    async def download_file(self, client_id, request_uuid, callback, finish_callback, **kwargs):
        for progress in (25, 50, 75, 100):
            await asyncio.sleep(0.2)
            callback(client_id, request_uuid, {"download_progress": {
                "progress": progress, "current": progress, "total": 100, "speed": 125, "eta": 0,
            }})
        finish_callback(client_id, request_uuid)

    async def hf_download(self, callback, **kwargs):
        def report(cid, rid, data):
            callback(cid, rid, "download_progress", data["download_progress"])
        await self.download_file(callback=report, **kwargs)

    hf_file_download = hf_download
    modelscope_download = hf_download


def create_mock_app(directory=ROOT / "resources" / "mock"):
    settings = directory / "ssui_config.json"
    config = ConfigService(str(settings))
    if not settings.exists():
        config.get_settings().installed_models = [
            ModelInfo(name=f"Mock {base}", path=f"mock://models/{base}.safetensors",
                      base_model=base, description="Mock checkpoint", tags=[])
            for base in ("sd-1", "sdxl", "flux", "flux-2")
        ]
    tasks = TaskService()
    ws = WebSocketService()
    scheduler = MockScheduler(tasks, ws)
    app = create_app(config_service=config, model_service=MockModels(config), scheduler=scheduler,
                     script_service=MockScripts(scheduler), websocket_service=ws, task_service=tasks,
                     resources_dir=str(directory), load_extension_scripts=False, use_model_filesystem=False)

    # Keep local file APIs away from unrelated browser origins. Never contact model hubs.
    origins = {f"http://{host}:{port}" for host in ("localhost", "127.0.0.1")
               for port in (1420, 7420, 7422)}

    @app.middleware("http")
    async def local_requests(request: Request, call_next):
        origin = request.headers.get("origin")
        if origin and origin not in origins:
            return JSONResponse({"error": "Local development only"}, status_code=403)

        def reply(data, status_code=200):
            headers = {"Access-Control-Allow-Origin": origin} if origin else {}
            return JSONResponse(data, status_code=status_code, headers=headers)

        path = request.url.path
        if request.method == "POST" and path == "/api/preset_models/speed-test":
            return reply({"items": []})
        if path.startswith("/api/studio/jobs"):
            return reply({"detail": "Studio GPU jobs are unavailable in mock mode"}, 503)
        if request.method == "GET":
            if path == "/api/resources/":
                return reply({"ram": {"total": 8 << 30, "available": 6 << 30, "used": 2 << 30},
                              "gpus": [], "gpu_error": None})
            if path == "/api/available_models":
                return reply([m.model_dump() for m in config.get_installed_models()])
            if path == "/api/adapter-info":
                return reply({"detail": "Unknown installed LoRA"}, 404)
            if path == "/api/modelscope/models":
                return reply([])
            if path.startswith("/api/modelscope/models/"):
                from server.modelscope import normalize
                return reply(normalize({"id": path.split("/models/", 1)[1]}))
            if path == "/api/preset_models":
                model = dict(name="Mock SD", source="mock/demo", base="sd-1", type="main",
                             description="Local mock checkpoint")
                return reply({"items": [{**model, "id": "mock-sd", "imageUrl": "", "size": "0 MB",
                                         "models": [model]}]})
            if path == "/api/civitai/models":
                return reply({"items": [], "metadata": {"totalPages": 0}})
            if path == "/api/hf/models":
                return reply([])
            if path.startswith("/api/hf/models/"):
                return reply({"id": path.split("/models/", 1)[1], "siblings": []})
            if path == "/api/model" and "model_path" in request.query_params:
                for model in config.get_installed_models():
                    if model.path == request.query_params["model_path"]:
                        return reply(model.model_dump())
                return reply({"error": "Unknown mock model"}, status_code=404)
        return await call_next(request)

    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"])
    return app


if __name__ == "__main__":
    uvicorn.run(create_mock_app(), host="127.0.0.1", port=7422)
