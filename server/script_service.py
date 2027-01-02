from backend.code_trust import require_script, trusted_extension
import ast
from ssui.backend_adapter import public_type_module
import os
from typing import TYPE_CHECKING, Dict, Any, get_type_hints, get_origin, get_args, Union
import types
from server.conversation import infer_conversation
from server.models import FlowOperatorInfo, ScriptFunctionInfo
from ss_executor import SSLoader, search_project_root
from ss_executor.model import Task
from flow_compiler import compile_flow_file

if TYPE_CHECKING:
    from ss_executor.scheduler import TaskScheduler


class ScriptService:
    def __init__(self, scheduler: "TaskScheduler"):
        self.scheduler = scheduler

    def get_script_functions(self, script_path: str) -> Dict[str, Any]:
        try:
            script_path = self.resolve_script_path(script_path)
            if not os.path.exists(script_path):
                return {"error": "Script path not found"}

            project_root = search_project_root(os.path.dirname(script_path))
            if project_root is None:
                return {"error": "Project root not found"}

            loader = SSLoader()
            try:
                loader.load(script_path)
                loader.Execute()
            finally:
                loader.close()

            def getTypeName(t):
                if get_origin(t) in (Union, types.UnionType):
                    return "typing.Union[" + ", ".join(getTypeName(a) for a in get_args(t)) + "]"
                result = ""
                if hasattr(t, "__module__"):
                    result += public_type_module(t.__module__) + "."
                result += t.__name__
                if hasattr(t, "__args__"):
                    result += "["
                    result += ", ".join([getTypeName(t) for t in t.__args__])
                    result += "]"
                return result

            functions = {}
            for func, param_types, return_type in loader.callables:
                hints = get_type_hints(func)
                param_types = {name: hints.get(name, value) for name, value in param_types.items()}
                return_type = hints.get("return", return_type)
                functions[func.__name__] = ScriptFunctionInfo(
                    params={param: getTypeName(param_types[param]) for param in param_types},
                    returns=(
                        [getTypeName(t) for t in return_type.__args__]
                        if get_origin(return_type) is tuple
                        else [getTypeName(return_type)]
                    ),
                    conversation=infer_conversation(param_types, return_type),
                )
            return functions
        except Exception as e:
            return {"error": str(e)}

    async def prepare_script(self, script_path: str, callable: str) -> Dict[str, Any]:
        try:
            script_path = self.resolve_script_path(script_path)
            if not os.path.exists(script_path):
                return {"error": "Path not found"}

            return await self.scheduler.run_task(
                Task(script=script_path, callable=callable, is_prepare=True, use_sandbox=True)
            )
        except Exception as e:
            return {"error": str(e)}

    async def execute_script(
        self, script_path: str, callable: str, params: Dict[str, Any],
        details: Dict[str, Any], task_id: str | None = None,
    ) -> Dict[str, Any]:
        try:
            script_path = self.resolve_script_path(script_path)
            return await self.scheduler.run_task(
                Task(
                    **({"task_id": task_id} if task_id else {}),
                    script=script_path,
                    callable=callable,
                    params=params,
                    details=details,
                    is_prepare=False,
                    use_sandbox=True,
                )
            )
        except Exception as e:
            return {"error": str(e)}

    def resolve_script_path(self, script_path: str) -> str:
        """Return an executable script path, compiling ``.flow`` on demand."""
        normalized = require_script(script_path)
        if normalized.lower().endswith(".flow"):
            return require_script(compile_flow_file(normalized))
        return normalized

    def compile_flow(self, flow_path: str) -> Dict[str, Any]:
        try:
            return {"success": True, "script_path": compile_flow_file(require_script(flow_path))}
        except Exception as e:
            return {"error": str(e)}

    def get_flow_operators(self, flow_path: str) -> Dict[str, Any]:
        """Describe typed project and extension callables without executing them."""
        directory = os.path.dirname(os.path.abspath(flow_path))
        if not os.path.isdir(directory):
            return {"error": "Flow directory not found"}
        operators: list[FlowOperatorInfo] = []
        errors: list[dict[str, str]] = []

        def return_types(annotation, fallback=None):
            if annotation is None:
                return [fallback] if fallback else []
            source = ast.unparse(annotation)
            if isinstance(annotation, ast.Subscript) and ast.unparse(annotation.value) in ("tuple", "Tuple"):
                value = annotation.slice
                return [ast.unparse(item) for item in value.elts] if isinstance(value, ast.Tuple) else [ast.unparse(value)]
            return [] if source in ("None", "NoneType") else [source]

        def add_callable(module, source_name, node, callable_name=None, fallback_return=None):
            args = [*node.args.posonlyargs, *node.args.args]
            public_args = [arg for arg in args if arg.arg not in ("self", "cls", "config")]
            if any(arg.annotation is None for arg in public_args):
                return
            name = callable_name or node.name
            operators.append(FlowOperatorInfo(
                module=module, name=name, callable=name,
                params={arg.arg: ast.unparse(arg.annotation) for arg in public_args},
                returns=return_types(node.returns, fallback_return), source=source_name,
            ))

        def inspect_file(path, module, source_name):
            try:
                with open(path, "r", encoding="utf-8") as source:
                    tree = ast.parse(source.read(), filename=source_name)
                for node in tree.body:
                    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and not node.name.startswith("_"):
                        add_callable(module, source_name, node)
                    elif isinstance(node, ast.ClassDef) and not node.name.startswith("_"):
                        for method in node.body:
                            if isinstance(method, (ast.FunctionDef, ast.AsyncFunctionDef)) and method.name == "load":
                                add_callable(module, source_name, method, f"{node.name}.load", node.name)
            except (OSError, UnicodeError, SyntaxError) as exc:
                errors.append({"source": source_name, "error": str(exc)})

        for filename in sorted(os.listdir(directory)):
            if not filename.endswith(".py") or filename.endswith(".flow.py"):
                continue
            module = filename[:-3]
            if not module.isidentifier():
                errors.append({"source": filename, "error": "filename is not a valid Python module name"})
                continue
            inspect_file(os.path.join(directory, filename), module, filename)

        extensions_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "extensions"))
        from backend.application import MODULES
        families = {"ssui_image": "image", "ssui_video": "video",
                    "ssui_motion": "motion", "ssui_voice": "voice",
                    "ssui_3dmodel": "mesh", "ssui_llm": "llm"}
        if os.path.isdir(extensions_root):
            for extension in sorted(os.listdir(extensions_root)):
                extension_path = os.path.join(extensions_root, extension)
                if not os.path.isdir(extension_path) or not trusted_extension(extension_path):
                    continue
                for package in sorted(os.listdir(extension_path)):
                    package_path = os.path.join(extension_path, package)
                    if not package.startswith("ssui_") or not os.path.isdir(package_path):
                        continue
                    for filename in sorted(os.listdir(package_path)):
                        if filename.endswith(".py") and filename != "__init__.py":
                            module = f"{package}.{filename[:-3]}"
                            family = families.get(package)
                            source = os.path.join(package_path, filename)
                            if filename[:-3] in MODULES.get(family, ()):
                                source = os.path.join(os.path.dirname(__file__), "..", "backend", "plugins", family, filename)
                            inspect_file(source, module, f"{module}.py")
        return {"operators": operators, "errors": errors}

    def get_torch_version(self) -> str:
        import torch
        return torch.torch_version.__version__

    def get_device_info(self) -> str:
        import torch
        if torch.cuda.is_available():
            return torch.cuda.get_device_name(0)
        else:
            return "cpu"
