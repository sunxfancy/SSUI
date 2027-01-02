from ssui import Image, Mesh, SSUIConfig, workflow
from reference_media import color_cube

config = SSUIConfig()


@workflow
def generate(image: Image) -> Mesh:
    if image is not None:
        return color_cube(image)
