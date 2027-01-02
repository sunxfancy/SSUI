from ssui import workflow, Prompt, Image
from ssui_image.SDXL import SDXLModel, SDXLClip, SDXLLatent, SDXLLora, SDXLMergeLora, SDXLDenoise, SDXLLatentDecode
from ssui_image.SDXL import SDXLControlNet, SDXLIPAdapter
from ssui_image.Training import Training, TrainLora
from ssui.config import SSUIConfig
from typing import List, Tuple

config = SSUIConfig()

@workflow
def txt2img(model: SDXLModel, positive: Prompt, negative: Prompt) -> Image:
    positive, negative = SDXLClip(config("Prompt To Condition"), model, positive, negative)
    latent = SDXLLatent(config("Create Empty Latent"))
    latent = SDXLDenoise(config("Denoise"), model, latent, positive, negative)
    return SDXLLatentDecode(config("Latent to Image"), model, latent)


@workflow
def txt2imgWithLora(model: SDXLModel, loras: List[SDXLLora], positive: Prompt, negative: Prompt) -> Tuple[Image, Image]:
    model_w_lora = SDXLMergeLora(config("Apply Lora"), model, loras)
    pos, neg = SDXLClip(config("Prompt To Condition"), model, positive, negative)
    latent = SDXLLatent(config("Create Empty Latent"))
    result = SDXLDenoise(config("Denoise"), model, latent, pos, neg)
    image = SDXLLatentDecode(config("Latent to Image"), model, result)

    # Reuse sampling parameters (including seed) for both branches.
    pos2, neg2 = SDXLClip(config("Prompt To Condition with Lora"), model_w_lora, positive, negative)
    result2 = SDXLDenoise(config("Denoise"), model_w_lora, latent, pos2, neg2)
    image2 = SDXLLatentDecode(config("Latent to Image with Lora"), model_w_lora, result2)
    return image, image2


@workflow
def txt2imgWithRef(model: SDXLModel, positive: Prompt, negative: Prompt, reference: SDXLIPAdapter) -> Image:
    pos, neg = SDXLClip(config("Prompt To Condition"), model, positive, negative)
    latent = SDXLLatent(config("Create Empty Latent"))
    result = SDXLDenoise(config("Denoise"), model, latent, pos, neg, ip_adapter=reference)
    return SDXLLatentDecode(config("Latent to Image"), model, result)


@workflow
def txt2imgWithControlNet(model: SDXLModel, control: SDXLControlNet, positive: Prompt, negative: Prompt) -> Image:
    positive, negative = SDXLClip(config("Prompt To Condition"), model, positive, negative)
    latent = SDXLLatent(config("Create Empty Latent"))
    latent = SDXLDenoise(config("Denoise"), model, latent, positive, negative, control)
    return SDXLLatentDecode(config("Latent to Image"), model, latent)


@workflow
def txt2imgControlled(model: SDXLModel, positive: Prompt, negative: Prompt,
                      control: SDXLControlNet, reference: SDXLIPAdapter) -> Image:
    pos, neg = SDXLClip(config("Prompt To Condition"), model, positive, negative)
    latent = SDXLLatent(config("Create Empty Latent"))
    result = SDXLDenoise(config("Denoise"), model, latent, pos, neg, control=control, ip_adapter=reference)
    return SDXLLatentDecode(config("Latent to Image"), model, result)


@workflow
def trainLora(model: SDXLModel, options: Training) -> Image:
    return TrainLora(config("Train LoRA"), model, options)
