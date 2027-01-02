from backend.code_trust import require_script, trusted_extension
import asyncio
import datetime
import os
from backend.native_tools import configure_native_tools

configure_native_tools()
from fastapi.encoders import jsonable_encoder
import websockets
import json
from typing import Dict, Optional, Union
import logging
import sys
import uuid
import importlib

project_root = os.path.abspath(os.path.dirname(os.path.dirname(__file__)))

from backend.extension_paths import add_extension_path

# Prefer bundled extension runtimes to incompatible site-packages.
extensions_root = os.path.join(project_root, "extensions")
for dir in os.listdir(extensions_root):
    yaml_path = os.path.join(extensions_root, dir, "ssextension.yaml")
    if os.path.exists(yaml_path) and trusted_extension(os.path.dirname(yaml_path)):
        add_extension_path(os.path.join(extensions_root, dir))


from ss_executor.loader import SSLoader, search_project_root
from ssui.base import Audio, Image, Mesh, MotionClip, SkeletonAnimation, Video
from ss_executor.sandbox import Sandbox
from ss_executor.model import KillMessage, TaskStatus, Task, ExecutorRegister, RegisterResponse, UpdateStatus, TaskResult, ExeMessage
import traceback

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


# Public factories used by UI loaders. Never import a user-selected module.
PARAM_FACTORIES = {
    "ssui.base.Audio.load",
    "ssui.base.Image.load",
    "ssui.base.Mesh.load",
    "ssui.base.Prompt.create",
    "ssui_3dmodel.Pixal3D.LoadPixal3DImage",
    "ssui_3dmodel.Pixal3D.Pixal3DModel.load",
    "ssui_3dmodel.ShapE.ShapEModel.load",
    "ssui_3dmodel.Trellis.TrellisModel.load",
    "ssui_3dmodel.Trellis2.Trellis2Model.load",
    "ssui_image.Flux.FluxControlNet.load",
    "ssui_image.Flux.FluxControlNet.load_many",
    "ssui_image.Flux.FluxIPAdapter.load",
    "ssui_image.Flux.FluxLora.load_one",
    "ssui_image.Flux.FluxModel.load",
    "ssui_image.Flux2.Flux2KleinModel.load",
    "ssui_image.MOSSImage.MOSSImageModel.load",
    "ssui_image.PipelineControl.QwenBaseModel.load",
    "ssui_image.PipelineControl.QwenControlNet.load",
    "ssui_image.PipelineControl.QwenControlNet.load_many",
    "ssui_image.PipelineControl.SD35ControlNet.load",
    "ssui_image.PipelineControl.SD35ControlNet.load_many",
    "ssui_image.PipelineControl.SD35Model.load",
    "ssui_image.PixelArt.AgentPaintAsset.load",
    "ssui_image.PixelArt.PixelSrcAsset.load",
    "ssui_image.SD1.SD1ControlNet.load",
    "ssui_image.SD1.SD1ControlNet.load_many",
    "ssui_image.SD1.SD1IPAdapter.load",
    "ssui_image.SD1.SD1Lora.load_one",
    "ssui_image.SD1.SD1Model.load",
    "ssui_image.SDXL.SDXLControlNet.load",
    "ssui_image.SDXL.SDXLControlNet.load_many",
    "ssui_image.SDXL.SDXLIPAdapter.load",
    "ssui_image.SDXL.SDXLLora.load_one",
    "ssui_image.SDXL.SDXLModel.load",
    "ssui_image.Training.Training.load",
    "ssui_llm.Qwen.QwenModel.load",
    "ssui_llm.Text.TextModel.load",
    "ssui_motion.MDM.MDMModel.load",
    "ssui_video.AnimateDiff.AnimateDiffModel.load",
    "ssui_video.CogVideo.CogVideoModel.load",
    "ssui_video.CogVideo2B.CogVideo2BModel.load",
    "ssui_video.Hunyuan.HunyuanImageToVideoModel.load",
    "ssui_video.Hunyuan.HunyuanVideoModel.load",
    "ssui_video.LTX2.LTXAdapters.load",
    "ssui_video.QwenImage.QwenImageEditModel.load",
    "ssui_video.QwenImage.QwenImageModel.load",
    "ssui_video.Wan.WanVideoModel.load",
    "ssui_video.Wan2.Wan2I2VModel.load",
    "ssui_video.Wan2.Wan2T2VModel.load",
    "ssui_video.Wan21.Wan21T2V13BModel.load_local",
    "ssui_video.Wan21Resident.Wan21Model.load",
    "ssui_video.Wan22.Wan22I2VA14BModel.load",
    "ssui_video.Wan22.Wan22T2VA14BModel.load",
    "ssui_video.Wan22.Wan22TI2VModel.load",
}


def convert_task_param(param):
    """Materialize nested parameter descriptors emitted by UI components."""
    if isinstance(param, list):
        return [convert_task_param(item) for item in param]
    if not isinstance(param, dict):
        return param
    if "function" in param:
        name = param["function"]
        if not isinstance(name, str) or name not in PARAM_FACTORIES:
            raise PermissionError(f"Unsupported parameter factory: {name!r}")
        params = {
            key: convert_task_param(value)
            for key, value in param.get("params", {}).items()
        }

        parts = name.split(".")
        current = __import__(parts[0])
        prefix = parts[0]
        for part in parts[1:]:
            prefix += "." + part
            # UI descriptors may refer to an SDK submodule the workflow did not import.
            current = getattr(current, part) if hasattr(current, part) else importlib.import_module(prefix)
        return current(**params)
    if set(param) == {"items"}:
        return [convert_task_param(item) for item in param["items"]]
    return {key: convert_task_param(value) for key, value in param.items()}


def convert_task_return(result, task_script):
    """Convert executor results into scheduler-safe values."""
    if isinstance(result, tuple):
        return [convert_task_return(item, task_script) for item in result]
    if isinstance(result, Image) or (isinstance(result, Video) and result.frames):
        from ss_executor.results import serialize_result
        payload = serialize_result(result, search_project_root(os.path.dirname(task_script)))
        if isinstance(result, Video):
            payload.update(fps=result.fps, metadata=result.metadata)
        return payload
    if isinstance(result, Video):
        if result.path:
            return {"type": "video", "path": result.path, "metadata": result.metadata}
        raise ValueError("Video result contains neither a path nor frames")
    if isinstance(result, MotionClip):
        if not result.path or not os.path.isfile(result.path):
            raise ValueError("Generated motion has no preview manifest")
        return {"type": "motion_clip", "path": result.path, "npz_path": result.npz_path,
                "bvh_path": result.bvh_path, "model": result.model, "fps": result.fps,
                "frames": result.frames, "duration": result.frames / result.fps}
    if isinstance(result, SkeletonAnimation):
        from ssui_motion import export_bvh

        task_project_root = search_project_root(os.path.dirname(task_script))
        output_dir = os.path.join(task_project_root, "output")
        os.makedirs(output_dir, exist_ok=True)
        stem = os.path.join(output_dir, f"skeleton_{uuid.uuid4().hex}")
        path = stem + ".json"
        with open(path, "w", encoding="utf-8") as output:
            json.dump(result.to_dict(), output, ensure_ascii=False, indent=2)
        payload = {
            "type": "skeleton_animation",
            "path": path,
            "frames": len(result.frames),
            "duration": result.duration,
            "fps": result.fps,
        }
        try:
            bvh_path = stem + ".bvh"
            bvh = export_bvh(result, bvh_path)
            payload.update({
                "bvh_path": bvh_path,
                "retarget_path": stem + ".retarget.json",
                "retarget_rmse": bvh.report["rmse"],
            })
        except ValueError as export_error:
            payload["retarget_error"] = str(export_error)
        return payload
    if isinstance(result, Audio):
        task_project_root = search_project_root(os.path.dirname(task_script))
        output_dir = os.path.join(task_project_root, "output")
        os.makedirs(output_dir, exist_ok=True)
        extension = (result._format or "wav").lower().lstrip(".")
        path = os.path.join(output_dir, f"audio_{uuid.uuid4().hex}.{extension}")

        if result.path:
            import shutil
            shutil.copyfile(result.path, path)
        elif isinstance(result._audio, (bytes, bytearray)):
            with open(path, "wb") as output:
                output.write(result._audio)
        elif result._audio is not None:
            from backend.util.audio import write_audio
            write_audio(path, result._audio, result.sample_rate)
        else:
            raise ValueError("Audio result contains neither a path nor audio data")

        payload = {
            "type": "audio",
            "path": path,
            "format": extension,
            "sample_rate": result.sample_rate,
        }
        if getattr(result, "_text", None):
            payload["text"] = result._text
        return payload
    if isinstance(result, Mesh):
        if result.path:
            import shutil
            source = os.path.abspath(result.path)
            if not os.path.isfile(source) or os.path.splitext(source)[1].lower() != ".glb":
                raise ValueError("Mesh artifact must be an existing GLB file")
            task_project_root = search_project_root(os.path.dirname(task_script))
            output_dir = os.path.join(task_project_root, "output")
            os.makedirs(output_dir, exist_ok=True)
            path = os.path.join(output_dir, f"mesh_{uuid.uuid4().hex}.glb")
            shutil.copyfile(source, path)
            return {"type": "mesh", "path": path, "format": "glb"}
        if result._model is None:
            raise ValueError("Mesh result contains no model data")
        task_project_root = search_project_root(os.path.dirname(task_script))
        output_dir = os.path.join(task_project_root, "output")
        os.makedirs(output_dir, exist_ok=True)
        path = os.path.join(output_dir, f"mesh_{uuid.uuid4().hex}.glb")
        result._model.export(path)
        artifacts = getattr(result, "artifacts", {})
        if getattr(result, "export_obj", False):
            import json
            stem = os.path.splitext(path)[0]
            result._model.export(stem + ".obj")
            with open(stem + ".json", "w", encoding="utf-8") as report:
                json.dump(result.quality, report, indent=2, ensure_ascii=False)
            artifacts = {**artifacts, "OBJ": stem + ".obj", "JSON": stem + ".json"}
        preview_path = getattr(result, "preview_path", None)
        if not preview_path:
            import json
            import numpy as np
            import trimesh
            geometries = result._model.dump() if isinstance(result._model, trimesh.Scene) else [result._model]
            preview = []
            budget = max(1, 30000 // max(1, len(geometries)))
            for index, geometry in enumerate(geometries):
                if not isinstance(geometry, trimesh.Trimesh) or not len(geometry.faces):
                    continue
                indices = np.linspace(0, len(geometry.faces) - 1, min(budget, len(geometry.faces)), dtype=int)
                sample = geometry.submesh([indices], append=True)
                preview.append({"name": geometry.metadata.get("name", f"part_{index}"),
                                "vertices": sample.vertices.tolist(), "faces": sample.faces.tolist()})
            preview_path = path + ".preview.json"
            with open(preview_path, "w", encoding="utf-8") as stream:
                json.dump(preview, stream)
        return {"type": "mesh", "path": path, "format": "glb",
                "preview_path": preview_path, "artifacts": artifacts,
                "quality": getattr(result, "quality", None)}
    return result

class Executor:
    def __init__(self, scheduler_url: str = None, backend_application=None):
        from backend.application import create_application
        self._owns_backend = backend_application is None
        self.backend_application = create_application() if self._owns_backend else backend_application
        self.scheduler_url = scheduler_url or os.environ.get(
            "SSUI_SCHEDULER_URL", "ws://localhost:5000/"
        )
        self.current_task: Optional[Task] = None
        self.is_running = True

    async def connect(self):
        """连接到调度器服务器"""
        while self.is_running:
            try:
                # Long native GPU/mesh calls may delay this process's event loop.
                async with websockets.connect(self.scheduler_url, ping_timeout=None) as websocket:
                    # 发送注册消息
                    register_message = ExecutorRegister(
                        host="localhost",  # 这里应该使用实际的host
                        port=0,  # 这里应该使用实际的port
                        max_tasks=1,
                        capabilities=[]
                    )
                    await websocket.send(register_message.model_dump_json())
                    logger.info("已连接到调度器服务器")

                    # 接收注册响应
                    message = await websocket.recv()
                    try:
                        response = ExeMessage.validate_json(message)
                        if isinstance(response, RegisterResponse):
                            logger.info(f"{response.message}")
                        else:
                            logger.error(f"注册失败: 收到未知消息类型")
                    except Exception as e:
                        logger.error(f"解析注册响应失败: {e}")

                    # 开始接收任务
                    await self._handle_messages(websocket)

            except Exception as e:
                logger.error(f"连接错误: {e}")
                await asyncio.sleep(5)  # 等待5秒后重试

    async def _handle_messages(self, websocket):
        """处理来自调度器的消息"""
        while self.is_running:
            try:
                # 使用ExeMessage解析消息
                async for message in websocket:
                    logger.info(f"收到消息: {message}")
                    exe_message = ExeMessage.validate_json(message, strict=True)
                    if isinstance(exe_message, Task):
                        await self._handle_task(websocket, exe_message)
                    elif isinstance(exe_message, UpdateStatus):
                        logger.info(f"收到更新状态消息: {exe_message}")
                    elif isinstance(exe_message, KillMessage):
                        logger.info(f"收到停止消息")
                        self.is_running = False
                        return
                    else:
                        logger.error(f"收到未知消息类型: {exe_message}")
            except Exception as e:
                logger.error(f"处理消息时出错: {e} \n{traceback.format_exc()}")
                break

    def _execute_task(self, task: Task):
        from ssui.backend_adapter import backend_scope
        with backend_scope(self.backend_application):
            return self._execute_in_scope(task)

    def _execute_in_scope(self, task: Task):
        if not task.use_sandbox:
            raise PermissionError("Executor tasks must use RestrictedPython")
        loader = SSLoader(use_sandbox=True, backend_application=self.backend_application)
        loader.load(require_script(task.script))
        loader.Execute()

        if task.is_prepare:
            # 执行prepare pass
            result = loader.GetConfig(task.callable)
            print("执行器结果：")
            print(result)
        else:
            # 执行execute pass
            def find_callable(loader: SSLoader, callable: str):
                for func, param_types, return_type in loader.callables:
                    if func.__name__ == callable:
                        return func, param_types, return_type
                raise ValueError(f"未找到可调用函数: {callable}")

            func, param_types, return_type = find_callable(loader, task.callable)
            print(task.script, task.callable, task.params, task.details)
            new_params = {}
            for name, param in task.params.items():
                print(name, param)
                new_params[name] = convert_task_param(param)

            # 注入配置
            loader.config._update = task.details
            # 执行
            result = func(**new_params)

            # 确保返回一个数组
            if not isinstance(result, tuple):
                result = (result,)

            result = convert_task_return(result, task.script)

        return result

    async def _handle_task(self, websocket, task: Task):
        """处理单个任务"""
        logger.info(f"开始执行任务 {task.task_id}")
        self.current_task = task
        try:
            # 发送任务开始状态
            status_update = UpdateStatus(
                task_id=task.task_id,
                status=TaskStatus.RUNNING
            )
            await websocket.send(status_update.model_dump_json())

            result = await asyncio.to_thread(self._execute_task, task)

            # 发送任务完成状态和结果
            task_result = TaskResult(
                task_id=task.task_id,
                status=TaskStatus.COMPLETED,
                result=jsonable_encoder(result)
            )
            await websocket.send(task_result.model_dump_json())

        except Exception as e:
            # 发送任务失败状态
            task_result = TaskResult(
                task_id=task.task_id,
                status=TaskStatus.FAILED,
                error=str(e) + '\n' + traceback.format_exc()
            )
            await websocket.send(task_result.model_dump_json())

        finally:
            self.current_task = None

def main():
    print("executor_main.py 启动")
    import ssui
    import ssui_image
    async def _start():
        executor = Executor()
        try:
            await executor.connect()
        finally:
            if executor._owns_backend:
                executor.backend_application.close()
    asyncio.run(_start())

if __name__ == "__main__":
    main()
