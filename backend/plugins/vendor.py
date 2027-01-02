"""Resolve exact bundled packages without adding vendor roots to sys.path.

Only the application composition root installs this finder. Subprocess runtimes
do not install it and can use a separately installed newer DiffSynth.
"""
import importlib.abc
import importlib.util
from pathlib import Path
import sys


class BundledPackages(importlib.abc.MetaPathFinder):
    def __init__(self):
        from backend.code_trust import trusted_extension
        root = Path(__file__).resolve().parents[2] / "extensions"
        self.packages = {}
        for family, packages in {
            "Video": ("diffsynth",),
            "Voice": ("vendor/cosyvoice", "vendor/matcha"),
            "3D-Model": ("vendor/pixal3d", "vendor/trellis", "vendor/stdgen",
                         "vendor/tsr", "vendor/dinov2"),
        }.items():
            if not trusted_extension(root / family):
                continue
            for relative in packages:
                directory = root / family / relative
                if (directory / "__init__.py").is_file():
                    self.packages[directory.name] = directory

    def find_spec(self, fullname, path=None, target=None):
        directory = self.packages.get(fullname)
        if directory is None:
            return None
        return importlib.util.spec_from_file_location(fullname, directory / "__init__.py",
            submodule_search_locations=[str(directory)])


def install_bundled_packages():
    if not any(isinstance(finder, BundledPackages) for finder in sys.meta_path):
        sys.meta_path.insert(0, BundledPackages())
