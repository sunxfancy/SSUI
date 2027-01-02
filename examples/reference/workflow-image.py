from ssui import Image, SSUIConfig, workflow
from reference_media import negative

config = SSUIConfig()


@workflow
def generate(image: Image) -> Image:
    if image is not None:
        return negative(image)
