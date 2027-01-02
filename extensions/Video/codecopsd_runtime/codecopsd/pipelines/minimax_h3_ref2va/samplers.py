"""On-Policy Codec Distillation for Efficient All-in-One Video Generation (CodecOPSD).

Authors: Boyang Wang, Kevin Blackburn-Matzen, Oindrila Saha, Matheus Gadelha, Zezhou Cheng

Copyright (c) 2026 The CodecOPSD Authors. All rights reserved.

Few-step sampler for MiniMax-H3 (reference to video). The released base runs 49 transformer calls; a published
step-distilled version runs 6. V1.5 uses the same six steps during training.

- "pika": Pika H3 Flex (`Pika-Labs/Pika-H3-Flex`, file `ref2va/adapter.safetensors`): a rank-128 LoRA on every row of the
  released Ref2VA transformer. 6 calls on the knots 1000 / 750 / 500 / 250 / 100 / 40 / 0 (sigma x 1000 before the
  released shift); after each call the clean prediction is re-noised to the next sigma with fresh noise (diffusers'
  `MiniMaxH3Scheduler(stochastic_sampling=True)`, as diffusers' `PikaH3FlexModularPipeline` samples it).

It keeps the CodecOPSD layout and conditioning (silent clean audio rows, references at t = 0.999); an outside LoRA acts
on every row, while the CodecOPSD LoRA uses its own token scope.
"""

from types import SimpleNamespace

import torch
import torch.nn.functional as F
from ...h3.scheduling_minimax_h3 import MiniMaxH3Scheduler
from safetensors.torch import load_file
from torch import nn

from ...configs import load

SAMPLERS = ("pika", "base")
PIKA_KNOTS = load("minimax_h3_ref2va")["samplers"]["pika"]["knots"]


class AllRowsLoRALinear(nn.Module):
    """A frozen linear layer plus an outside LoRA on every row, unmerged as PEFT computes it: `base(x) + B(A(x)) * scale`."""

    def __init__(self, base, down, up, scale):
        super().__init__()
        self.base, self.scale = base, scale
        self.down = nn.Parameter(down, requires_grad=False)
        self.up = nn.Parameter(up, requires_grad=False)

    @property
    def weight(self):  # the base layer's, for code that reads the dtype or device of a projection
        return self.base.weight

    def forward(self, x):
        y = self.base(x)
        lora = F.linear(F.linear(x, self.down.to(x.dtype)), self.up.to(x.dtype))
        if torch.is_grad_enabled():
            return y + lora * self.scale
        return y.add_(lora.mul_(self.scale))  # in place, same values: two output-sized buffers less (80 GB GPUs)


def load_pika_adapter(transformer, path):
    """Pika H3 Flex's Ref2VA adapter (PEFT names `{module}.lora_{A,B}.default.weight`, rank = alpha = 128) on every row
    of `transformer`, in its dtype. Load it before the CodecOPSD LoRA, which then wraps these layers."""
    state = load_file(path)
    names = sorted({key.split(".lora_")[0] for key in state})
    dtype = transformer.transformer_blocks[0].attn.to_k.weight.dtype
    for name in names:
        down, up = state[f"{name}.lora_A.default.weight"], state[f"{name}.lora_B.default.weight"]
        parent, child = name.rsplit(".", 1)
        module = transformer.get_submodule(parent)
        base = module[int(child)] if child.isdigit() else getattr(module, child)
        if not isinstance(base, nn.Linear):
            raise TypeError(f"{name}: load the Pika adapter before any other LoRA, found {type(base).__name__}")
        layer = AllRowsLoRALinear(base, down.to(dtype), up.to(dtype), 1.0)  # alpha / rank = 128 / 128
        if child.isdigit():
            module[int(child)] = layer
        else:
            setattr(module, child, layer)
    return len(names)


def few_step(sampler, scheduler_config, device):
    """The scheduler of the few-step sampler (Pika H3 Flex), as SimpleNamespace(scheduler)."""
    if sampler == "pika":
        scheduler = MiniMaxH3Scheduler.from_config(scheduler_config, stochastic_sampling=True, shift_provided_sigmas=True)
        scheduler.set_timesteps(sigmas=[k / 1000 for k in PIKA_KNOTS], device=device)
        return SimpleNamespace(scheduler=scheduler)
    raise ValueError(f"the few-step sampler is 'pika', not {sampler!r}")
