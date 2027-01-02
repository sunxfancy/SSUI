"""Workflow adapter for mesh.Pixal3D."""
from ssui.backend_adapter import initialize_adapter
from ssui.annotation import param
from ssui.controller import Random, Slider, Switch

_delegate = initialize_adapter(globals(), "mesh.Pixal3D")

LoadPixal3DImage = _delegate("LoadPixal3DImage")

GenPixal3DModel = _delegate("GenPixal3DModel")
GenPixal3DModel = param("texture_steps", Slider(1, 50, 1), default=12)(GenPixal3DModel)
GenPixal3DModel = param("shape_steps", Slider(1, 50, 1), default=12)(GenPixal3DModel)
GenPixal3DModel = param("sparse_structure_steps", Slider(1, 50, 1), default=12)(GenPixal3DModel)
GenPixal3DModel = param("resolution", Slider(1024, 1536, 512), default=1024)(GenPixal3DModel)
GenPixal3DModel = param("fov_degrees", Slider(5, 120, 1), default=30)(GenPixal3DModel)
GenPixal3DModel = param("auto_camera", Switch(), default=True)(GenPixal3DModel)
GenPixal3DModel = param("seed", Random(), default=42)(GenPixal3DModel)
