"""Workflow adapter for motion.pose."""
from ssui.backend_adapter import initialize_adapter

_delegate = initialize_adapter(globals(), "motion.pose")

recognize_pose = _delegate("recognize_pose")
