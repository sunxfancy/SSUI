"""Workflow adapter for voice.Cosyvoice."""
from ssui.backend_adapter import initialize_adapter
from ssui.annotation import param
from ssui.controller import Random, Switch, Slider

_delegate = initialize_adapter(globals(), "voice.Cosyvoice")

GenVoice = _delegate("GenVoice")
GenVoice = param("speaker_id", Slider(0, 100, 1), default=0)(GenVoice)
GenVoice = param("zero_shot_prompt", Switch(), default=True)(GenVoice)
GenVoice = param("use_zero_shot", Switch(), default=True)(GenVoice)
GenVoice = param("seed", Random(), default=42)(GenVoice)
