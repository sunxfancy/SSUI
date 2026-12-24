from ssui import Image, Video, SSUIConfig, workflow
from reference_media import moving_card

config = SSUIConfig()


@workflow
def generate(image: Image) -> Video:
    if image is not None:
        return moving_card(image)
