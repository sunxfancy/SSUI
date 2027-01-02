from ssui import workflow, Prompt, Image
from ssui_image.Flux import FluxModel, FluxClip, FluxLatent, FluxLora, FluxMergeLora, FluxDenoise, FluxLatentDecode
from ssui_image.Flux import FluxControlNet, FluxIPAdapter
from ssui.config import SSUIConfig
from typing import List

config = SSUIConfig()

@workflow
def txt2img(model: FluxModel, positive: Prompt, negative: Prompt) -> Image:
    positive, negative = FluxClip(config("Prompt To Condition"), model, positive, negative)
    latent = FluxLatent(config("Create Empty Latent"))
    latent = FluxDenoise(config("Denoise"), model, latent, positive, negative)
    return FluxLatentDecode(config("Latent to Image"), model, latent)


@workflow
def txt2imgWithLora(model: FluxModel, loras: List[FluxLora], positive: Prompt, negative: Prompt) -> Image:
    adapted = FluxMergeLora(config("Apply Lora"), model, loras)
    pos, neg = FluxClip(config("Prompt To Condition"), adapted, positive, negative)
    latent = FluxLatent(config("Create Empty Latent"))
    result = FluxDenoise(config("Denoise"), adapted, latent, pos, neg)
    return FluxLatentDecode(config("Latent to Image"), adapted, result)


@workflow
def txt2imgWithRef(model: FluxModel, positive: Prompt, negative: Prompt, reference: FluxIPAdapter) -> Image:
    pos, neg = FluxClip(config("Prompt To Condition"), model, positive, negative)
    latent = FluxLatent(config("Create Empty Latent"))
    result = FluxDenoise(config("Denoise"), model, latent, pos, neg, ip_adapter=reference)
    return FluxLatentDecode(config("Latent to Image"), model, result)


@workflow
def txt2imgWithControlNet(model: FluxModel, control: FluxControlNet, positive: Prompt, negative: Prompt) -> Image:
    positive, negative = FluxClip(config("Prompt To Condition"), model, positive, negative)
    latent = FluxLatent(config("Create Empty Latent"))
    latent = FluxDenoise(config("Denoise"), model, latent, positive, negative, control)
    return FluxLatentDecode(config("Latent to Image"), model, latent)


@workflow
def txt2imgControlled(model: FluxModel, positive: Prompt, negative: Prompt,
                      control: FluxControlNet, reference: FluxIPAdapter) -> Image:
    pos, neg = FluxClip(config("Prompt To Condition"), model, positive, negative)
    latent = FluxLatent(config("Create Empty Latent"))
    result = FluxDenoise(config("Denoise"), model, latent, pos, neg, control=control, ip_adapter=reference)
    return FluxLatentDecode(config("Latent to Image"), model, result)
