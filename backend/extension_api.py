"""Extension API compatibility, shared by server and executor discovery."""
from pathlib import Path
from typing import Dict, Optional

import yaml
from pydantic import BaseModel, Field

API_VERSION = "1.0"


class ExtensionServerConfig(BaseModel):
    venv: str = Field(default="shared", description="The virtual environment to use for the extension")
    dependencies: list[str] = Field(default=[], description="The dependencies to install for the extension")
    packages: list[str] = Field(default=[], description="The SSUI SDK packages provided by the extension (e.g. ssui_image)")
    main: str = Field(default="extension.py", description="The main file to run for the extension")


class ExtensionWebUIConfig(BaseModel):
    dist: str = Field(default="dist", description="The dist directory for the extension")
    mount: str = Field(default="", pattern=r"^([A-Za-z0-9_-]+/)*[A-Za-z0-9_-]*$", description="The mount directory for the dist path")
    file_opener: Optional[list[Dict[str, str]]] = Field(default=None, description="The file openers to extend")


class Extension(BaseModel):
    name: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]*$", description="The extension route identifier")
    api_version: str = API_VERSION
    path: str = Field(description="The path to the extension")
    version: str = Field(description="The version of the extension")
    server: ExtensionServerConfig = Field(default=ExtensionServerConfig(), description="The server configuration for the extension")
    web_ui: ExtensionWebUIConfig = Field(default=ExtensionWebUIConfig(), description="The web UI configuration for the extension")


def read_manifest(directory) -> Extension:
    with (Path(directory) / "ssextension.yaml").open(encoding="utf-8") as source:
        manifest = yaml.safe_load(source)
    if not isinstance(manifest, dict):
        raise ValueError("Expected a mapping in ssextension.yaml")
    requested = manifest.get("api_version", "1.0")
    if requested != API_VERSION:
        raise ValueError(f"Unsupported api_version {requested!r}, expected {API_VERSION!r}")
    root = Path(directory)
    extension = Extension.model_validate({
        **manifest, "path": str(root), "name": manifest.get("name", root.name),
    })
    for child in (extension.server.main, extension.web_ui.dist):
        if child and not (root / child).resolve().is_relative_to(root.resolve()):
            raise PermissionError(f"Extension path escapes its directory: {child}")
    return extension
