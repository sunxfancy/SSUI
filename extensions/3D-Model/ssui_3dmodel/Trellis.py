"""Workflow adapter for mesh.Trellis."""
from ssui.backend_adapter import initialize_adapter
from ssui.annotation import param
from ssui.controller import Random, Switch, Slider, Select

_delegate = initialize_adapter(globals(), "mesh.Trellis")

GenModel = _delegate("GenModel")
GenModel = param("export_mode", Select("vertex_colors", "gaussian_texture"), default="vertex_colors" if WINDOWS_ARM64 else "gaussian_texture")(GenModel)
GenModel = param("slat_cfg", Slider(0, 15, 0.1), default=3.0)(GenModel)
GenModel = param("slat_steps", Slider(1, 50, 1), default=12)(GenModel)
GenModel = param("sparse_structure_cfg", Slider(0, 15, 0.1), default=7.5)(GenModel)
GenModel = param("sparse_structure_steps", Slider(1, 50, 1), default=12)(GenModel)
GenModel = param("preprocess_image", Switch(), default=True)(GenModel)
GenModel = param("seed", Random(), default=42)(GenModel)
