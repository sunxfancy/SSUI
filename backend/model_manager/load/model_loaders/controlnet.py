# Copyright (c) 2024, Lincoln D. Stein and the InvokeAI Development Team
"""Class for ControlNet model loading in """

from pathlib import Path
from typing import Optional

from diffusers import ControlNetModel

from backend.model_manager import (
    AnyModel,
    AnyModelConfig,
)
from backend.model_manager.config import (
    BaseModelType,
    ControlNetCheckpointConfig,
    ModelFormat,
    ModelType,
    SubModelType,
)
from backend.model_manager.load.model_loader_registry import ModelLoaderRegistry
from backend.model_manager.load.model_loaders.generic_diffusers import GenericDiffusersLoader


@ModelLoaderRegistry.register(
    base=BaseModelType.StableDiffusion1, type=ModelType.ControlNet, format=ModelFormat.Diffusers
)
@ModelLoaderRegistry.register(
    base=BaseModelType.StableDiffusion1, type=ModelType.ControlNet, format=ModelFormat.Checkpoint
)
@ModelLoaderRegistry.register(
    base=BaseModelType.StableDiffusion2, type=ModelType.ControlNet, format=ModelFormat.Diffusers
)
@ModelLoaderRegistry.register(
    base=BaseModelType.StableDiffusion2, type=ModelType.ControlNet, format=ModelFormat.Checkpoint
)
@ModelLoaderRegistry.register(
    base=BaseModelType.StableDiffusionXL, type=ModelType.ControlNet, format=ModelFormat.Diffusers
)
@ModelLoaderRegistry.register(
    base=BaseModelType.StableDiffusionXL, type=ModelType.ControlNet, format=ModelFormat.Checkpoint
)
class ControlNetLoader(GenericDiffusersLoader):
    """Class to load ControlNet models."""

    def _load_model(
        self,
        config: AnyModelConfig,
        submodel_type: Optional[SubModelType] = None,
    ) -> AnyModel:
        if isinstance(config, ControlNetCheckpointConfig):
            # Some XL releases ship a raw Diffusers state dict with no config.
            # from_single_file otherwise attempts a remote Canny config lookup.
            if config.base == BaseModelType.StableDiffusionXL and Path(config.path).suffix == ".safetensors":
                import torch
                from safetensors import safe_open
                from safetensors.torch import load_file

                with safe_open(str(config.path), framework="pt") as f:
                    keys = set(f.keys())
                if {"controlnet_cond_embedding.conv_in.weight", "add_embedding.linear_1.weight",
                    "down_blocks.2.attentions.1.transformer_blocks.9.attn2.to_k.weight"} <= keys:
                    with torch.device("meta"):
                        net = ControlNetModel(
                            addition_embed_type="text_time", addition_time_embed_dim=256,
                            attention_head_dim=(5, 10, 20), block_out_channels=(320, 640, 1280),
                            cross_attention_dim=2048, projection_class_embeddings_input_dim=2816,
                            down_block_types=("DownBlock2D", "CrossAttnDownBlock2D", "CrossAttnDownBlock2D"),
                            transformer_layers_per_block=(1, 2, 10), use_linear_projection=True,
                        )
                    net.load_state_dict(load_file(str(config.path)), strict=True, assign=True)
                    return net.to(dtype=self._torch_dtype).eval()
            return ControlNetModel.from_single_file(
                config.path,
                torch_dtype=self._torch_dtype,
            )
        else:
            return super()._load_model(config, submodel_type)
