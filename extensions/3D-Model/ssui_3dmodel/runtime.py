"""Compatibility import for backend.plugins.mesh.runtime."""
import sys
from importlib import import_module

sys.modules[__name__] = import_module("backend.plugins.mesh.runtime")
