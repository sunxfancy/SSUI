import importlib.util
import logging
import os
import re
import sys
from types import ModuleType
from typing import Optional

from fastapi import APIRouter, FastAPI
from fastapi.staticfiles import StaticFiles

from backend.code_trust import WARNING, trusted_extension_location
from backend.extension_api import Extension, ExtensionServerConfig, ExtensionWebUIConfig, read_manifest
from backend.extension_paths import add_extension_path
from .opener_service import FileOpenerManager

logger = logging.getLogger(__name__)


class ExtensionManager:
    """
    ExtensionManager 类用于管理服务器扩展。
    
    该类采用单例模式设计，负责扩展的检测、加载和管理。它可以：
    - 从指定目录检测可用的扩展
    - 加载扩展的配置信息
    - 加载扩展的Python脚本
    - 为扩展设置静态文件API
    
    扩展通过ssextension.yaml文件进行配置，该文件定义了扩展的名称、版本、
    服务器配置和Web UI配置等信息。
    """

    @classmethod
    def instance(cls):
        if not hasattr(cls, "_instance"):
            cls._instance = cls()
        return cls._instance

    def __init__(self, path: Optional[str] = None):
        self.errors: dict[str, str] = {}
        self.modules: dict[str, Optional[ModuleType]] = {}
        self.extensions: dict[str, Extension] = {}
        if path is None:
            path = os.path.join(os.path.dirname(__file__), "..", "extensions")
            path = os.path.normpath(path)
        self.path = path

    def loadExtension(self, yaml_path: str, dir: str):
        directory = os.path.join(self.path, dir)
        if not trusted_extension_location(directory):
            logger.warning("Skipping untrusted extension %s. %s Add its absolute directory to "
                           "SSUI_TRUSTED_EXTENSIONS and restart Server and Executor to approve.", directory, WARNING)
            return
        if os.path.abspath(yaml_path) != os.path.abspath(os.path.join(directory, "ssextension.yaml")):
            raise ValueError("Expected ssextension.yaml in the extension directory")
        extension = read_manifest(directory)
        if extension.name in self.extensions:
            raise ValueError(f"Duplicate extension name {extension.name}")
        self.extensions[extension.name] = extension

    def _failed(self, directory, exc):
        self.errors[directory] = str(exc)
        logger.warning("Skipping extension %s: %s", directory, exc)

    def detectExtensions(self, app: FastAPI, *, load_scripts: bool = True):
        self.errors.clear()
        self.extensions.clear()
        self.modules.clear()
        for directory in sorted(os.listdir(self.path)):
            yaml_path = os.path.join(self.path, directory, "ssextension.yaml")
            if os.path.isfile(yaml_path):
                try:
                    self.loadExtension(yaml_path, directory)
                except Exception as exc:
                    self._failed(directory, exc)

        if load_scripts:
            self.loadPythonScripts(app)
        self.setFileAPIforExtension(app)
        self.loadFileOpener()

    def getExtensions(self, name: str) -> Extension:
        return self.extensions[name]
    
    def loadPythonScripts(self, app: FastAPI):
        for name, extension in list(self.extensions.items()):
            if not extension.server.main:
                continue
            script_path = os.path.join(extension.path, extension.server.main)
            old_path = sys.path[:]
            route_count = len(app.router.routes)
            try:
                add_extension_path(os.path.dirname(script_path))
                spec = importlib.util.spec_from_file_location(name, script_path)
                if spec is None or spec.loader is None:
                    raise ValueError("Expected a Python entry point")
                module = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(module)
                router = getattr(module, "app", None)
                if router is not None:
                    if not isinstance(router, APIRouter):
                        raise TypeError("Extension app must be a fastapi.APIRouter")
                    app.include_router(router, prefix=f"/extension/{name}")
                self.modules[name] = module
            except (Exception, SystemExit) as exc:
                sys.path[:] = old_path
                del app.router.routes[route_count:]
                del self.extensions[name]
                self._failed(os.path.basename(extension.path), exc)

    def setFileAPIforExtension(self, app: FastAPI):
        for name, extension in self.extensions.items():
            if extension.web_ui and extension.web_ui.dist:
                mount = extension.web_ui.mount
                dist_path = os.path.normpath(os.path.join(extension.path, extension.web_ui.dist))
                # check_dir=False：dist 构建完成后无需重启 server 即可生效
                app.mount(
                    f"/extension/{name}/{mount}",
                    StaticFiles(directory=dist_path, check_dir=False),
                    name=name,
                )
                print(f"Setting static files for {name} at {dist_path}")
                if not os.path.exists(dist_path):
                    print(
                        f"警告: {name} 的 dist 目录不存在，静态文件将在构建扩展 UI 后生效: {dist_path}"
                    )

    def loadFileOpener(self):
        def parseFileOpener(file_opener: str):
            match = re.match(r"^([^()]+)\((.*?)\)([^()]*)$", file_opener)
            if match:
                url_path = match.group(1)
                pattern = match.group(2)
                url_rest = match.group(3)
                return url_path, pattern, url_rest
            return None

        for name, extension in self.extensions.items():
            if extension.web_ui and extension.web_ui.file_opener:
                for dic in extension.web_ui.file_opener:
                    for opener_name, file_opener in dic.items():
                        pattern = parseFileOpener(file_opener)
                        if pattern:
                            if pattern[1].startswith("*"):
                                file_extension = pattern[1][1:]
                            else:
                                file_extension = pattern[1]
                            FileOpenerManager.instance().register_opener(
                                opener_name,
                                file_extension,
                                f'/extension/{name}'+pattern[0],
                                pattern[2]
                            )
                        
