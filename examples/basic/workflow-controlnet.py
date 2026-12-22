from ssui import Image, Prompt, workflow
from ssui.config import SSUIConfig
from ssui_image.PipelineControl import (
    QwenBaseModel, QwenControlNet, SD35Model, SD35ControlNet, generate,
)

config = SSUIConfig()


@workflow
def sd35ControlNet(model: SD35Model, control: SD35ControlNet, positive: Prompt, negative: Prompt) -> Image:
    return generate(config("Denoise"), model, control, positive, negative)


@workflow
def qwenImageControlNet(model: QwenBaseModel, control: QwenControlNet, positive: Prompt, negative: Prompt) -> Image:
    return generate(config("Denoise"), model, control, positive, negative)
