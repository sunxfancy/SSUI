"""Workflow adapter for video.LTX2."""
from ssui.backend_adapter import initialize_adapter
from ssui.annotation import param
from ssui.controller import Random, Slider, Switch, Select

_delegate = initialize_adapter(globals(), "video.LTX2")

LTX2TextToVideo = _delegate("LTX2TextToVideo")
LTX2TextToVideo = param("enhance_prompt", Switch(), default=False)(LTX2TextToVideo)
LTX2TextToVideo = param("offload", Select("none", "cpu", "disk"), default="disk")(LTX2TextToVideo)
LTX2TextToVideo = param("quantization", Select("none", "fp8-cast"), default="none")(LTX2TextToVideo)
LTX2TextToVideo = param("width", Slider(64, 1024, 64), default=768)(LTX2TextToVideo)
LTX2TextToVideo = param("height", Slider(64, 1024, 64), default=512)(LTX2TextToVideo)
LTX2TextToVideo = param("num_frames", Slider(9, 497, 8), default=121)(LTX2TextToVideo)
LTX2TextToVideo = param("seed", Random(), default=42)(LTX2TextToVideo)

LTX2ImageToVideo = _delegate("LTX2ImageToVideo")
LTX2ImageToVideo = param("enhance_prompt", Switch(), default=False)(LTX2ImageToVideo)
LTX2ImageToVideo = param("offload", Select("none", "cpu", "disk"), default="disk")(LTX2ImageToVideo)
LTX2ImageToVideo = param("quantization", Select("none", "fp8-cast"), default="none")(LTX2ImageToVideo)
LTX2ImageToVideo = param("image_strength", Slider(0, 1, 0.05), default=0.8)(LTX2ImageToVideo)
LTX2ImageToVideo = param("width", Slider(32, 1024, 32), default=768)(LTX2ImageToVideo)
LTX2ImageToVideo = param("height", Slider(32, 1024, 32), default=512)(LTX2ImageToVideo)
LTX2ImageToVideo = param("num_inference_steps", Slider(1, 60, 1), default=40)(LTX2ImageToVideo)
LTX2ImageToVideo = param("num_frames", Slider(9, 497, 8), default=121)(LTX2ImageToVideo)
LTX2ImageToVideo = param("seed", Random(), default=42)(LTX2ImageToVideo)
