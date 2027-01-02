"""Workflow adapter for image.PixelArt."""
from ssui.backend_adapter import initialize_adapter
from ssui.annotation import param
from ssui.controller import Select, Slider, Switch

_delegate = initialize_adapter(globals(), "image.PixelArt")

RenderAgentPaint = _delegate("RenderAgentPaint")
RenderAgentPaint = param("frame", Slider(0, 255, 1), default=0)(RenderAgentPaint)
RenderAgentPaint = param("scale", Slider(1, 16, 1), default=1)(RenderAgentPaint)

RenderPixelSrc = _delegate("RenderPixelSrc")
RenderPixelSrc = param("spritesheet", Switch(), default=False)(RenderPixelSrc)
RenderPixelSrc = param("scale", Slider(1, 16, 1), default=1)(RenderPixelSrc)

FinalizePixelArt = _delegate("FinalizePixelArt")
FinalizePixelArt = param("preview_scale", Slider(1, 16, 1), default=1)(FinalizePixelArt)
FinalizePixelArt = param("downsample", Select("box", "nearest"), default="box")(FinalizePixelArt)
FinalizePixelArt = param("alpha_threshold", Slider(0, 255, 1), default=128)(FinalizePixelArt)
FinalizePixelArt = param("colors", Slider(2, 256, 1), default=24)(FinalizePixelArt)
FinalizePixelArt = param("height", Slider(8, 512, 1), default=64)(FinalizePixelArt)
FinalizePixelArt = param("width", Slider(8, 512, 1), default=64)(FinalizePixelArt)

finalize_pixel_art_image = _delegate("finalize_pixel_art_image")
