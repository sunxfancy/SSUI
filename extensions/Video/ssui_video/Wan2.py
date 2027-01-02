"""Workflow adapter for video.Wan2."""
from ssui.backend_adapter import initialize_adapter
from ssui.annotation import param
from ssui.controller import Random, Slider, Switch

_delegate = initialize_adapter(globals(), "video.Wan2")

Wan2TextToVideo = _delegate("Wan2TextToVideo")
Wan2TextToVideo = param("tiled", Switch(), default=True)(Wan2TextToVideo)
Wan2TextToVideo = param("width", Slider(16, 1280, 16), default=832)(Wan2TextToVideo)
Wan2TextToVideo = param("height", Slider(16, 1280, 16), default=480)(Wan2TextToVideo)
Wan2TextToVideo = param("cfg_scale", Slider(1, 10, 0.1), default=5)(Wan2TextToVideo)
Wan2TextToVideo = param("num_inference_steps", Slider(1, 100, 1), default=50)(Wan2TextToVideo)
Wan2TextToVideo = param("num_frames", Slider(1, 200, 1), default=81)(Wan2TextToVideo)
Wan2TextToVideo = param("seed", Random(), default=42)(Wan2TextToVideo)

Wan2ImageToVideo = _delegate("Wan2ImageToVideo")
Wan2ImageToVideo = param("tiled", Switch(), default=True)(Wan2ImageToVideo)
Wan2ImageToVideo = param("width", Slider(16, 1280, 16), default=832)(Wan2ImageToVideo)
Wan2ImageToVideo = param("height", Slider(16, 1280, 16), default=480)(Wan2ImageToVideo)
Wan2ImageToVideo = param("num_inference_steps", Slider(1, 100, 1), default=50)(Wan2ImageToVideo)
Wan2ImageToVideo = param("num_frames", Slider(1, 200, 1), default=81)(Wan2ImageToVideo)
Wan2ImageToVideo = param("seed", Random(), default=42)(Wan2ImageToVideo)
