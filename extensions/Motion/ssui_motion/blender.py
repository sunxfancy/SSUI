"""Workflow adapter for motion.blender."""
from ssui.backend_adapter import initialize_adapter

_delegate = initialize_adapter(globals(), "motion.blender")

render_blender_comparison = _delegate("render_blender_comparison")
