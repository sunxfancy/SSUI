"""Compatibility import for backend.plugins.image.api.denoise."""
import sys
from importlib import import_module

sys.modules[__name__] = import_module("backend.plugins.image.api.denoise")
