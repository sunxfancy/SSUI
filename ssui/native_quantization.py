"""The H3 worker also imports this module directly by filename."""
import sys
from backend import native_quantization as _implementation
from backend.native_quantization import *

sys.modules[__name__] = _implementation
