"""Workflow adapter for video.CogVideo."""
from ssui.backend_adapter import initialize_adapter
from ssui.annotation import param
from ssui.controller import Random, Slider

_delegate = initialize_adapter(globals(), "video.CogVideo")

CogVideoTextToVideo = _delegate("CogVideoTextToVideo")
CogVideoTextToVideo = param("width", Slider(16, 1024, 16), default=720)(CogVideoTextToVideo)
CogVideoTextToVideo = param("height", Slider(16, 1024, 16), default=480)(CogVideoTextToVideo)
CogVideoTextToVideo = param("num_inference_steps", Slider(1, 50, 1), default=20)(CogVideoTextToVideo)
CogVideoTextToVideo = param("num_frames", Slider(9, 201, 8), default=49)(CogVideoTextToVideo)
CogVideoTextToVideo = param("seed", Random(), default=42)(CogVideoTextToVideo)
