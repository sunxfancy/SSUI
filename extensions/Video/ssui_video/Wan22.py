"""Workflow adapter for video.Wan22."""
from ssui.backend_adapter import initialize_adapter
from ssui.annotation import param
from ssui.controller import Random, Slider, Switch

_delegate = initialize_adapter(globals(), "video.Wan22")

Wan22TextToVideo = _delegate("Wan22TextToVideo")
Wan22TextToVideo = param("tiled", Switch(), default=True)(Wan22TextToVideo)
Wan22TextToVideo = param("width", Slider(16, 1280, 16), default=832)(Wan22TextToVideo)
Wan22TextToVideo = param("height", Slider(16, 1280, 16), default=480)(Wan22TextToVideo)
Wan22TextToVideo = param("num_inference_steps", Slider(1, 100, 1), default=50)(Wan22TextToVideo)
Wan22TextToVideo = param("num_frames", Slider(1, 300, 1), default=81)(Wan22TextToVideo)
Wan22TextToVideo = param("seed", Random(), default=42)(Wan22TextToVideo)

Wan22ImageToVideo = _delegate("Wan22ImageToVideo")
Wan22ImageToVideo = param("tiled", Switch(), default=True)(Wan22ImageToVideo)
Wan22ImageToVideo = param("width", Slider(16, 1280, 16), default=832)(Wan22ImageToVideo)
Wan22ImageToVideo = param("height", Slider(16, 1280, 16), default=480)(Wan22ImageToVideo)
Wan22ImageToVideo = param("num_inference_steps", Slider(1, 100, 1), default=50)(Wan22ImageToVideo)
Wan22ImageToVideo = param("num_frames", Slider(1, 300, 1), default=81)(Wan22ImageToVideo)
Wan22ImageToVideo = param("seed", Random(), default=42)(Wan22ImageToVideo)

Wan22T2VA14BTextToVideo = _delegate("Wan22T2VA14BTextToVideo")
Wan22T2VA14BTextToVideo = param("tiled", Switch(), default=True)(Wan22T2VA14BTextToVideo)
Wan22T2VA14BTextToVideo = param("switch_diT_boundary", Slider(0, 1, 0.05), default=0.875)(Wan22T2VA14BTextToVideo)
Wan22T2VA14BTextToVideo = param("width", Slider(16, 1280, 16), default=832)(Wan22T2VA14BTextToVideo)
Wan22T2VA14BTextToVideo = param("height", Slider(16, 1280, 16), default=480)(Wan22T2VA14BTextToVideo)
Wan22T2VA14BTextToVideo = param("num_inference_steps", Slider(1, 100, 1), default=50)(Wan22T2VA14BTextToVideo)
Wan22T2VA14BTextToVideo = param("num_frames", Slider(1, 300, 1), default=81)(Wan22T2VA14BTextToVideo)
Wan22T2VA14BTextToVideo = param("seed", Random(), default=42)(Wan22T2VA14BTextToVideo)

Wan22I2VA14BImageToVideo = _delegate("Wan22I2VA14BImageToVideo")
Wan22I2VA14BImageToVideo = param("tiled", Switch(), default=True)(Wan22I2VA14BImageToVideo)
Wan22I2VA14BImageToVideo = param("switch_diT_boundary", Slider(0, 1, 0.05), default=0.9)(Wan22I2VA14BImageToVideo)
Wan22I2VA14BImageToVideo = param("width", Slider(16, 1280, 16), default=832)(Wan22I2VA14BImageToVideo)
Wan22I2VA14BImageToVideo = param("height", Slider(16, 1280, 16), default=480)(Wan22I2VA14BImageToVideo)
Wan22I2VA14BImageToVideo = param("num_inference_steps", Slider(1, 100, 1), default=50)(Wan22I2VA14BImageToVideo)
Wan22I2VA14BImageToVideo = param("num_frames", Slider(1, 300, 1), default=81)(Wan22I2VA14BImageToVideo)
Wan22I2VA14BImageToVideo = param("seed", Random(), default=42)(Wan22I2VA14BImageToVideo)
