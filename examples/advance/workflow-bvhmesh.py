from ssui import workflow, Image, Mesh
from ssui.config import SSUIConfig
from ssui_3dmodel.BvhMesh import BvhMeshModel, BvhMeshImageToMesh

config = SSUIConfig()


@workflow
def img2mesh_bvhmesh(image: Image) -> Mesh:
    return BvhMeshImageToMesh(config("Generate BvhMesh"), BvhMeshModel.local(), image)
