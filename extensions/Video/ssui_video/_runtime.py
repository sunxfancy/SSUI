"""Compatibility import for backend.plugins.video._runtime."""
import sys
from importlib import import_module

sys.modules[__name__] = import_module("backend.plugins.video._runtime")
