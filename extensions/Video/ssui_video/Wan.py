"""Workflow adapter for video.Wan."""
from ssui.backend_adapter import initialize_adapter
from ssui.annotation import param
from ssui.controller import Random, Slider, Switch

_delegate = initialize_adapter(globals(), "video.Wan")

WanImageTextToVideo = _delegate("WanImageTextToVideo")
WanImageTextToVideo = param("num_inference_steps", Slider(1, 100, 1), default=50)(WanImageTextToVideo)
WanImageTextToVideo = param("num_frames", Slider(1, 200, 1), default=49)(WanImageTextToVideo)
WanImageTextToVideo = param("tiled", Switch(), default=True)(WanImageTextToVideo)
WanImageTextToVideo = param("seed", Random(), default=42)(WanImageTextToVideo)
