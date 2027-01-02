"""Compatibility import for backend.plugins.video._ref_session."""
import sys
from importlib import import_module

sys.modules[__name__] = import_module("backend.plugins.video._ref_session")
