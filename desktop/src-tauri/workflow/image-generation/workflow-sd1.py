
from ssui import workflow, Prompt, Image
from ssui_image.SD1 import SD1Model, SD1Clip, SD1Latent, SD1Lora, SD1MergeLora, SD1Denoise, SD1LatentDecode
from ssui_image.SD1 import SD1ControlNet, SD1IPAdapter
from ssui_image.Training import Training, TrainLora
from ssui.config import SSUIConfig
from typing import List, Tuple

config = SSUIConfig()

@workflow
def txt2img(model: SD1Model, positive: Prompt, negative: Prompt) -> Image:
    positive, negative = SD1Clip(config("Prompt To Condition"), model, positive, negative)
    latent = SD1Latent(config("Create Empty Latent"))
    latent = SD1Denoise(config("Denoise"), model, latent, positive, negative)
    return SD1LatentDecode(config("Latent to Image"), model, latent)


@workflow
def txt2imgWithLora(model: SD1Model, loras: List[SD1Lora], positive: Prompt, negative: Prompt) -> Tuple[Image, Image]:
    model_w_lora = SD1MergeLora(config("Apply Lora"), model, loras)
    pos, neg = SD1Clip(config("Prompt To Condition"), model, positive, negative)
    latent = SD1Latent(config("Create Empty Latent"))
    result = SD1Denoise(config("Denoise"), model, latent, pos, neg)
    image = SD1LatentDecode(config("Latent to Image"), model, result)

    # Reuse sampling parameters (including seed) for both branches.
    pos2, neg2 = SD1Clip(config("Prompt To Condition with Lora"), model_w_lora, positive, negative)
    result2 = SD1Denoise(config("Denoise"), model_w_lora, latent, pos2, neg2)
    image2 = SD1LatentDecode(config("Latent to Image with Lora"), model_w_lora, result2)
    return image, image2


@workflow
def txt2imgWithRef(model: SD1Model, positive: Prompt, negative: Prompt, reference: SD1IPAdapter) -> Tuple[Image, Image]:
    pos, neg = SD1Clip(config("Prompt To Condition"), model, positive, negative)
    latent = SD1Latent(config("Create Empty Latent"))
    original = SD1Denoise(config("Denoise"), model, latent, pos, neg)
    image = SD1LatentDecode(config("Latent to Image"), model, original)
    guided = SD1Denoise(config("Denoise"), model, latent, pos, neg, ip_adapter=reference)
    return image, SD1LatentDecode(config("Reference to Image"), model, guided)


@workflow
def txt2imgWithControlNet(model: SD1Model, control: SD1ControlNet, positive: Prompt, negative: Prompt) -> Image:
    positive, negative = SD1Clip(config("Prompt To Condition"), model, positive, negative)
    latent = SD1Latent(config("Create Empty Latent"))
    latent = SD1Denoise(config("Denoise"), model, latent, positive, negative, control)
    return SD1LatentDecode(config("Latent to Image"), model, latent)


@workflow
def txt2imgControlled(model: SD1Model, positive: Prompt, negative: Prompt,
                      control: SD1ControlNet, reference: SD1IPAdapter) -> Image:
    pos, neg = SD1Clip(config("Prompt To Condition"), model, positive, negative)
    latent = SD1Latent(config("Create Empty Latent"))
    result = SD1Denoise(config("Denoise"), model, latent, pos, neg, control=control, ip_adapter=reference)
    return SD1LatentDecode(config("Latent to Image"), model, result)


@workflow
def trainLora(model: SD1Model, options: Training) -> Image:
    return TrainLora(config("Train LoRA"), model, options)
