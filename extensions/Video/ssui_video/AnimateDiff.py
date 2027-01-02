"""Workflow adapter for video.AnimateDiff."""
from ssui.backend_adapter import initialize_adapter
from ssui.annotation import param
from ssui.controller import Random, Slider

_delegate = initialize_adapter(globals(), "video.AnimateDiff")

AnimateDiffTextToVideo = _delegate("AnimateDiffTextToVideo")
AnimateDiffTextToVideo = param("denoising_strength", Slider(0, 1, 0.01), default=0.9)(AnimateDiffTextToVideo)
AnimateDiffTextToVideo = param("seed", Random(), default=42)(AnimateDiffTextToVideo)
AnimateDiffTextToVideo = param("num_inference_steps", Slider(2, 100, 1), default=20)(AnimateDiffTextToVideo)
AnimateDiffTextToVideo = param("cfg_scale", Slider(1, 20, 1), default=7.5)(AnimateDiffTextToVideo)
AnimateDiffTextToVideo = param("num_frames", Slider(2, 128, 1), default=8)(AnimateDiffTextToVideo)
AnimateDiffTextToVideo = param("height", Slider(64, 1024, 64), default=256)(AnimateDiffTextToVideo)
AnimateDiffTextToVideo = param("width", Slider(64, 1024, 64), default=256)(AnimateDiffTextToVideo)
