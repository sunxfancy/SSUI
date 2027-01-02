"""Workflow adapter for video.MiniMaxH3."""
from ssui.backend_adapter import initialize_adapter
from ssui.annotation import param
from ssui.controller import Random, Slider, Select, Switch

_delegate = initialize_adapter(globals(), "video.MiniMaxH3")

H3TextToVideo = _delegate("H3TextToVideo")
H3TextToVideo = param("cpu_offload", Switch(), default=True)(H3TextToVideo)
H3TextToVideo = param("quantization", Select("none", "int8", "nf4"), default="nf4" if os.path.isfile(os.path.join(H3_NF4_MODEL_ROOT, "minimax-h3-fl2va-pruned-nf4.safetensors")) else "none")(H3TextToVideo)
H3TextToVideo = param("width", Slider(32, 1536, 32), default=1344)(H3TextToVideo)
H3TextToVideo = param("height", Slider(32, 1536, 32), default=768)(H3TextToVideo)
H3TextToVideo = param("num_inference_steps", Slider(1, 60, 1), default=50)(H3TextToVideo)
H3TextToVideo = param("num_frames", Slider(5, 365, 1), default=124)(H3TextToVideo)
H3TextToVideo = param("seed", Random(), default=42)(H3TextToVideo)

H3ImageToVideo = _delegate("H3ImageToVideo")
H3ImageToVideo = param("cpu_offload", Switch(), default=True)(H3ImageToVideo)
H3ImageToVideo = param("quantization", Select("none", "int8", "nf4"), default="nf4" if os.path.isfile(os.path.join(H3_NF4_MODEL_ROOT, "minimax-h3-fl2va-pruned-nf4.safetensors")) else "none")(H3ImageToVideo)
H3ImageToVideo = param("width", Slider(32, 1536, 32), default=1344)(H3ImageToVideo)
H3ImageToVideo = param("height", Slider(32, 1536, 32), default=768)(H3ImageToVideo)
H3ImageToVideo = param("num_inference_steps", Slider(1, 60, 1), default=50)(H3ImageToVideo)
H3ImageToVideo = param("num_frames", Slider(5, 365, 1), default=124)(H3ImageToVideo)
H3ImageToVideo = param("seed", Random(), default=42)(H3ImageToVideo)

H3ReferenceToVideo = _delegate("H3ReferenceToVideo")
H3ReferenceToVideo = param("width", Slider(32, 1536, 32), default=832)(H3ReferenceToVideo)
H3ReferenceToVideo = param("height", Slider(32, 1536, 32), default=480)(H3ReferenceToVideo)
H3ReferenceToVideo = param("num_inference_steps", Slider(2, 60, 1), default=50)(H3ReferenceToVideo)
H3ReferenceToVideo = param("num_frames", Slider(5, 362, 17), default=124)(H3ReferenceToVideo)
H3ReferenceToVideo = param("seed", Random(), default=42)(H3ReferenceToVideo)
H3ReferenceToVideo = param("runtime", Select("CodecOPSD", "Dense"), default="CodecOPSD")(H3ReferenceToVideo)
H3ReferenceToVideo = param("keep_alive", Switch(), default=True)(H3ReferenceToVideo)
