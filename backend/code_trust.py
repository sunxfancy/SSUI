"""Local trust decisions. Never take authorization from a project or task."""
import os
from pathlib import Path

from backend.extension_api import read_manifest

INSTALL = Path(__file__).resolve().parents[1]
BUNDLED = {"3D-Model", "Audio", "example", "Image", "LLM", "Motion", "Video", "Voice"}
WARNING = ("Code may read/write files, access the network and run programs "
           "with your account privileges. Review all code and dependencies first.")


def approved(variable):
    for entry in os.environ.get(variable, "").split(os.pathsep):
        if entry and Path(entry).is_absolute():
            root = Path(entry).resolve()
            if root.parent != root:
                yield root


def project_roots():
    yield INSTALL / "examples"
    yield INSTALL / "desktop" / "src-tauri" / "workflow"
    yield from approved("SSUI_TRUSTED_PROJECTS")


def require_script(path):
    target = Path(path).resolve()
    if target.suffix.lower() not in {".py", ".flow"}:
        raise PermissionError("Expected a Python or Flow script")
    if not any(target.is_relative_to(root) for root in project_roots()):
        raise PermissionError(
            f"Untrusted workflow: {target}. {WARNING} To approve, add the absolute "
            "project directory to SSUI_TRUSTED_PROJECTS and restart Server and Executor."
        )
    return str(target)


def trusted_extension_location(directory):
    root = Path(directory).resolve()
    bundled = root.parent == INSTALL / "extensions" and root.name in BUNDLED
    if not bundled and root not in approved("SSUI_TRUSTED_EXTENSIONS"):
        return False
    return all((root / entry).resolve().is_relative_to(root)
               for entry in ("ssextension.yaml", "vendor"))


def trusted_extension(directory):
    """Filter incompatible plugins before registering any SDK import paths."""
    try:
        if not trusted_extension_location(directory):
            return False
        read_manifest(directory)
        return True
    except Exception:
        # Server discovery reports the precise manifest error and skips the plugin.
        return False
