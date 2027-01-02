"""Workflow adapter for video.Hunyuan."""
from ssui.backend_adapter import initialize_adapter
from ssui.annotation import param
from ssui.controller import Random, Slider

_delegate = initialize_adapter(globals(), "video.Hunyuan")

HunyuanTextToVideo = _delegate("HunyuanTextToVideo")
HunyuanTextToVideo = param("width", Slider(1, 1000, 1), default=384)(HunyuanTextToVideo)
HunyuanTextToVideo = param("height", Slider(1, 1000, 1), default=512)(HunyuanTextToVideo)
HunyuanTextToVideo = param("num_inference_steps", Slider(1, 50, 1), default=18)(HunyuanTextToVideo)
HunyuanTextToVideo = param("num_frames", Slider(1, 500, 1), default=129)(HunyuanTextToVideo)
HunyuanTextToVideo = param("seed", Random(), default=42)(HunyuanTextToVideo)

HunyuanImageToVideo = _delegate("HunyuanImageToVideo")
HunyuanImageToVideo = param("width", Slider(1, 1000, 1), default=1280)(HunyuanImageToVideo)
HunyuanImageToVideo = param("height", Slider(1, 1000, 1), default=720)(HunyuanImageToVideo)
HunyuanImageToVideo = param("num_inference_steps", Slider(1, 50, 1), default=24)(HunyuanImageToVideo)
HunyuanImageToVideo = param("num_frames", Slider(1, 500, 1), default=129)(HunyuanImageToVideo)
HunyuanImageToVideo = param("seed", Random(), default=42)(HunyuanImageToVideo)
