"""Workflow adapter for image.Flux."""
from ssui.backend_adapter import initialize_adapter
from ssui.annotation import param
from ssui.controller import Random, Select, Switch, Slider

_delegate = initialize_adapter(globals(), "image.Flux")

FluxClip = _delegate("FluxClip")
FluxClip = param("ignoreLastLayer", Switch(), default=False)(FluxClip)
FluxLatent = param(
    "height",
    Slider(1024, 4096, 64, labels=[1024, 1536, 1920, 2048, 3840, 4096]),
    default=1024,
)(FluxLatent)
FluxLatent = param(
    "width",
    Slider(1024, 4096, 64, labels=[1024, 1536, 1920, 2048, 3840, 4096]),
    default=1024,
)(FluxLatent)

FluxDenoise = _delegate("FluxDenoise")
FluxDenoise = param("seed", Random(), default=123454321)(FluxDenoise)
FluxDenoise = param("denoising_end", Slider(0, 1.0, 0.01), default=1.0)(FluxDenoise)
FluxDenoise = param("denoising_start", Slider(0, 1.0, 0.01), default=0.0)(FluxDenoise)
FluxDenoise = param("add_noise", Switch(), default=True)(FluxDenoise)
FluxDenoise = param("guidance", Slider(0, 15, 0.1), default=4.0)(FluxDenoise)
FluxDenoise = param("CFG_end_step", Slider(-1, 100, 1), default=-1)(FluxDenoise)
FluxDenoise = param("CFG_start_step", Slider(0, 100, 1), default=0)(FluxDenoise)
FluxDenoise = param("CFG", Slider(0, 15, 0.1), default=1.0)(FluxDenoise)
FluxDenoise = param(
    "steps",
    Slider(1, 100, 1, labels=[1, 10, 20, 30, 40, 50, 60, 70, 80, 90, 100]),
    default=4,
)(FluxDenoise)

FluxLatentDecode = _delegate("FluxLatentDecode")

FluxMergeLora = _delegate("FluxMergeLora")
