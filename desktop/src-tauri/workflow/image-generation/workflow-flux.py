from ssui import workflow, Prompt, Image
from ssui_image.Flux import FluxModel, FluxClip, FluxLatent, FluxLora, FluxMergeLora, FluxDenoise, FluxLatentDecode
from ssui_image.Flux import FluxControlNet, FluxIPAdapter
from ssui.config import SSUIConfig
from typing import List, Tuple

config = SSUIConfig()

@workflow
def txt2img(model: FluxModel, positive: Prompt, negative: Prompt) -> Image:
    positive, negative = FluxClip(config("Prompt To Condition"), model, positive, negative)
    latent = FluxLatent(config("Create Empty Latent"))
    latent = FluxDenoise(config("Denoise"), model, latent, positive, negative)
    return FluxLatentDecode(config("Latent to Image"), model, latent)


@workflow
def txt2imgWithLora(model: FluxModel, loras: List[FluxLora], positive: Prompt, negative: Prompt) -> Tuple[Image, Image]:
    model_w_lora = FluxMergeLora(config("Apply Lora"), model, loras)
    pos, neg = FluxClip(config("Prompt To Condition"), model, positive, negative)
    latent = FluxLatent(config("Create Empty Latent"))
    result = FluxDenoise(config("Denoise"), model, latent, pos, neg)
    image = FluxLatentDecode(config("Latent to Image"), model, result)

    # Reuse sampling parameters (including seed) for both branches.
    pos2, neg2 = FluxClip(config("Prompt To Condition with Lora"), model_w_lora, positive, negative)
    result2 = FluxDenoise(config("Denoise"), model_w_lora, latent, pos2, neg2)
    image2 = FluxLatentDecode(config("Latent to Image with Lora"), model_w_lora, result2)
    return image, image2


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
