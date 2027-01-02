"""Workflow adapter for motion.Kimodo."""
from ssui.backend_adapter import initialize_adapter
from ssui.annotation import param
from ssui.controller import Random, Select, Slider, Switch

_delegate = initialize_adapter(globals(), "motion.Kimodo")

KimodoTextToMotion = _delegate("KimodoTextToMotion")
KimodoTextToMotion = param("export_bvh", Switch(), default=False)(KimodoTextToMotion)
KimodoTextToMotion = param("text_encoder_device", Select("auto", "mps", "cuda", "cpu"), default="auto")(KimodoTextToMotion)
KimodoTextToMotion = param("device", Select("auto", "mps", "cuda", "cpu"), default="auto")(KimodoTextToMotion)
KimodoTextToMotion = param("seed", Random(), default=42)(KimodoTextToMotion)
KimodoTextToMotion = param("diffusion_steps", Slider(1, 200, 1), default=100)(KimodoTextToMotion)
KimodoTextToMotion = param("duration", Slider(1, 20, 0.5), default=5.0)(KimodoTextToMotion)
KimodoTextToMotion = param("model", Select(*KIMODO_MODELS), default="Kimodo-SOMA-RP-v1.1")(KimodoTextToMotion)

GenerateKimodoMotion = _delegate("GenerateKimodoMotion")
GenerateKimodoMotion = param("export_bvh", Switch(), default=True)(GenerateKimodoMotion)
GenerateKimodoMotion = param("text_encoder_device", Select("auto", "mps", "cuda", "cpu"), default="auto")(GenerateKimodoMotion)
GenerateKimodoMotion = param("device", Select("auto", "mps", "cuda", "cpu"), default="auto")(GenerateKimodoMotion)
GenerateKimodoMotion = param("seed", Random(), default=42)(GenerateKimodoMotion)
GenerateKimodoMotion = param("diffusion_steps", Slider(1, 200, 1), default=100)(GenerateKimodoMotion)
GenerateKimodoMotion = param("duration", Slider(1, 20, 0.5), default=5.0)(GenerateKimodoMotion)
GenerateKimodoMotion = param("model", Select(*KIMODO_MODELS), default="Kimodo-SOMA-RP-v1.1")(GenerateKimodoMotion)
