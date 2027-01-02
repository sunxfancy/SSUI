from typing import List, Optional, Union
from pathlib import Path
from backend.image_adapters import Reference, control_image, validate_range
from backend.lora import checkpoints, with_loras
import torch
import PIL

from backend.contracts.services import InferenceConfig as SSUIConfig
from .api.conditioning import BasicConditioningInfo, create_flux_conditioning
from .control_stack import control_fields, control_vaes
from .api.denoise import (
    ApplyRange,
    flux_decode_latents,
    flux_denoise_image,
    FluxControlNet as FluxControlNetField,
    FLuxLatents,
)
from .api.model import (
    ModelLoaderService,
    FluxModel as ApiFluxModel,
    T5EncoderModel,
    ClipModel,
    VAEModel,
    load_flux_model,
    LoRAModel,
    load_lora,
    ControlNetModel,
    load_controlnet,
    load_vae,
)
from backend.contracts.media import Prompt, Image


def getModelLoader(quantization: str = "none", cpu_offload: bool = False, *, model_loader):
    return model_loader(quantization, cpu_offload)


class FluxModel:
    def __init__(
        self,
        model_path: str = "",
        t5_encoder_path: str = "",
        clip_path: str = "",
        vae_path: str = "",
        transformer: Optional[ApiFluxModel] = None,
        t5_model: Optional[T5EncoderModel] = None,
        clip_model: Optional[ClipModel] = None,
        vae: Optional[VAEModel] = None,
    ):
        self.model_path = model_path
        self.t5_encoder_path = t5_encoder_path
        self.clip_path = clip_path
        self.vae_path = vae_path
        self.transformer = transformer
        self.t5_model = t5_model
        self.clip_model = clip_model
        self.vae = vae

    @staticmethod
    def load(model_path: str, t5_encoder_path: str, clip_path: str, vae_path: str, *,
             quantization: str = "none", cpu_offload: bool = False,
             lora_path="", lora_weight=1.0, model_loader):
        transformer, t5_model, clip_model, vae = load_flux_model(
            model_loader(quantization, cpu_offload), model_path, t5_encoder_path, clip_path, vae_path
        )
        model = FluxModel(model_path, t5_encoder_path, clip_path, vae_path, transformer, t5_model, clip_model, vae)
        adapters = [FluxLora.load_one(name, scale, model_loader=model_loader) for name, scale in checkpoints(lora_path, lora_weight)]
        return with_loras(model, adapters, "transformer", "clip_model", "t5_model") if adapters else model


class FluxCondition:
    def __init__(self, condition_info: Optional[BasicConditioningInfo] = None):
        self.condition_info = condition_info


def FluxClip(config: SSUIConfig, model: FluxModel, positive: Prompt, negative: Prompt):
    if config.is_prepare():
        return FluxCondition(), FluxCondition()

    print("FluxClip executed")
    print("ignoreLastLayer:", config["ignoreLastLayer"])
    print("positive:", positive.text)
    print("negative:", negative.text)

    positive_condition = create_flux_conditioning(
        positive.text, t5_encoder=model.t5_model, clip_model=model.clip_model
    )
    negative_condition = create_flux_conditioning(
        negative.text, t5_encoder=model.t5_model, clip_model=model.clip_model
    )

    return FluxCondition(positive_condition), FluxCondition(negative_condition)


class FluxLatent:
    def __init__(self, config: SSUIConfig, tensor: Optional[torch.Tensor] = None):
        self.width: int = config["width"]
        self.height: int = config["height"]
        self.tensor: Optional[torch.Tensor] = tensor

        if config.is_prepare():
            return

        print("FluxLatent executed")
        print("width:", self.width)
        print("height:", self.height)

    @staticmethod
    def from_image(image: Image) -> "FluxLatent":
        pass


class FluxLora:
    def __init__(self, path: str = "", lora: Optional[LoRAModel] = None, weight:float = 0.75):
        self.path = path
        self.lora = lora
        self.weight = weight
    @staticmethod
    def load_one(path: str, weight: float = 0.75, *, model_loader) -> "FluxLora":
        lora_model = load_lora(model_loader(), Path(path), weight)
        return FluxLora(path=path, lora=lora_model, weight=weight)

    @staticmethod
    def load(path: List[Path],weights: Optional[List[float]] = None, *, model_loader) ->"List[FluxLora]":
        if weights is not None and (len(path) != len(weights)):
            raise ValueError("LoRA paths list and weights list must have the same length")

        if weights is None: lora_weights = [0.75] * len(path)
        else:
            lora_weights = weights
        fluxlora = []
        for i, lora_path in enumerate(path):
            lora_models = load_lora(model_loader(),lora_path, lora_weights[i])
            fluxlora.append(FluxLora(lora=lora_models,weight=lora_weights[i]))

        return fluxlora


class FluxIPAdapter(Reference):
    def flux_model(self, device, dtype):
        from backend.flux.ip_adapter.state_dict_utils import infer_xlabs_ip_adapter_params_from_state_dict
        from backend.flux.ip_adapter.xlabs_ip_adapter_flux import XlabsIpAdapterFlux
        from safetensors.torch import load_file
        state = load_file(self.path)
        params = infer_xlabs_ip_adapter_params_from_state_dict(state)
        with torch.device("meta"):
            model = XlabsIpAdapterFlux(params)
        model.load_xlabs_state_dict(state, assign=True)
        return model.to(device, dtype).eval()


class FluxControlNet:
    """FLUX ControlNet workflow node (XLabs / InstantX).

    Pairs a FLUX ControlNet model file with a control image and tuning
    parameters. InstantX union ControlNets additionally need a VAE to encode
    the control image (pass ``vae_path``); XLabs ControlNets don't.
    """

    def __init__(
        self,
        path: str = "",
        image_path: str = "",
        controlnet: Optional[ControlNetModel] = None,
        image: Optional[PIL.Image.Image] = None,
        vae: Optional[VAEModel] = None,
        vae_path: str = "",
        weight: float = 1.0,
        resize_mode: str = "just_resize",
        instantx_control_mode: int = -1,
        begin_step_percent: float = 0.0,
        end_step_percent: float = 1.0,
    ):
        self.path = path
        self.image_path = image_path
        self.controlnet = controlnet
        self.image = image
        self.vae = vae
        self.vae_path = vae_path
        self.weight = weight
        self.resize_mode = resize_mode
        self.instantx_control_mode = instantx_control_mode
        self.begin_step_percent = begin_step_percent
        self.end_step_percent = end_step_percent

    @staticmethod
    def load(
        path: str,
        image_path: str,
        vae_path: str = "",
        weight: float = 1.0,
        resize_mode: str = "just_resize",
        instantx_control_mode: int = -1,
        begin_step_percent: float = 0.0,
        end_step_percent: float = 1.0,
        preprocess: str = "none", *, model_loader
    ) -> "FluxControlNet":
        validate_range(weight, begin_step_percent, end_step_percent)
        image = control_image(image_path, preprocess)
        controlnet = load_controlnet(model_loader(), Path(path))
        vae = load_vae(model_loader(), Path(vae_path)) if vae_path else None
        return FluxControlNet(
            path=path,
            image_path=image_path,
            controlnet=controlnet,
            image=image,
            vae=vae,
            vae_path=vae_path,
            weight=weight,
            resize_mode=resize_mode,
            instantx_control_mode=instantx_control_mode,
            begin_step_percent=begin_step_percent,
            end_step_percent=end_step_percent,
        )

    @staticmethod
    def load_many(controls: list[dict], *, model_loader) -> list["FluxControlNet"]:
        if not controls:
            raise ValueError("At least one ControlNet is required")
        return [FluxControlNet.load(model_loader=model_loader, **item) for item in controls]

    def to_api_field(self) -> FluxControlNetField:
        if self.controlnet is None or self.image is None:
            raise ValueError(
                "FluxControlNet is not loaded; call FluxControlNet.load() first."
            )
        return FluxControlNetField(
            image=self.image,
            control_model=self.controlnet.controlnet,
            control_weight=self.weight,
            apply_range=ApplyRange(
                begin_step_percent=self.begin_step_percent,
                end_step_percent=self.end_step_percent,
            ),
            resize_mode=self.resize_mode,
            instantx_control_mode=self.instantx_control_mode,
        )

def FluxDenoise(
    config,
    model: FluxModel,
    latent: FluxLatent,
    positive: FluxCondition,
    negative: FluxCondition,
    control: Optional[Union[FluxControlNet, list[FluxControlNet]]] = None,
    ip_adapter: Optional[FluxIPAdapter] = None,
):
    if config.is_prepare():
        return FluxLatent(config("DenoiseToLatents"))

    print("FluxDenoise executed")
    print("steps:", config["steps"])
    print("CFG:", config["CFG"])
    print("seed:", config["seed"])

    # 创建FLuxLatents对象
    init_latents = None
    if latent.tensor is not None:
        init_latents = FLuxLatents(tensor=latent.tensor)

    tensor = flux_denoise_image(
        model=model.transformer,
        positive=positive.condition_info,
        negative=negative.condition_info,
        init_latents=init_latents,
        seed=config["seed"],
        width=latent.width,
        height=latent.height,
        cfg_scale=config["CFG"],
        steps=config["steps"],
        cfg_scale_start_step=config["CFG_start_step"],
        cfg_scale_end_step=config["CFG_end_step"],
        guidance=config["guidance"],
        add_noise=config["add_noise"],
        denoising_start=config["denoising_start"],
        denoising_end=config["denoising_end"],
        control=control_fields(control),
        controlnet_vae=control_vaes(control),
        ip_adapter=ip_adapter,
    )
    return FluxLatent(config("DenoiseToLatents"), tensor.tensor)


def FluxLatentDecode(config, model: FluxModel, latent: FluxLatent):
    if config.is_prepare():
        return Image()

    print("FluxLatentDecode executed")

    # 创建FLuxLatents对象

    flux_latents = FLuxLatents(tensor=latent.tensor)

    image = flux_decode_latents(model.vae, flux_latents)
    return Image(image)

def FluxMergeLora(
    config,
    model: FluxModel,
    loraModel: List[FluxLora]
):
    if config.is_prepare():
        return FluxModel()
    return with_loras(model, loraModel, "transformer", "clip_model", "t5_model")
