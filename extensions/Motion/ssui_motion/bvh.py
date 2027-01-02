"""Workflow adapter for motion.bvh."""
from ssui.backend_adapter import initialize_adapter

_delegate = initialize_adapter(globals(), "motion.bvh")

joint_positions = _delegate("joint_positions")

to_bvh = _delegate("to_bvh")

export_bvh = _delegate("export_bvh")
