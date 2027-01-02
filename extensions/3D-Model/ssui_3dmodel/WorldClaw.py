"""Workflow adapter for mesh.WorldClaw."""
from ssui.backend_adapter import initialize_adapter
from ssui.annotation import param
from ssui.controller import Random, Select, Slider

_delegate = initialize_adapter(globals(), "mesh.WorldClaw")

build_worldclaw_scene = _delegate("build_worldclaw_scene")

GenWorldClawScene = _delegate("GenWorldClawScene")
GenWorldClawScene = param("terrain_resolution", Select(32, 64, 128, 256), default=64)(GenWorldClawScene)
GenWorldClawScene = param("world_size", Slider(32, 512, 1), default=128)(GenWorldClawScene)
GenWorldClawScene = param("seed", Random(), default=42)(GenWorldClawScene)
