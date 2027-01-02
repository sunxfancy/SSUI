from ssui import Image, workflow
from ssui.config import SSUIConfig
from integration_pixels import transform

config = SSUIConfig()


@workflow
def generate(image: Image) -> Image:
    if image is not None:
        return transform(image)
