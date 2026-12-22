"""Versioned, pickle-free restart state for the frozen-UNet AdamW trainer."""
import json
from pathlib import Path

import torch
from safetensors import safe_open
from safetensors.torch import save_file


class Checkpoint:
    def __init__(self, path, fingerprint, interval, source=None):
        self.path = Path(path)
        self.fingerprint = fingerprint
        self.interval = interval
        self.source = source
        self.losses = []
        self.start = 0

    def bind(self, adapters, optimizer, generator, losses, steps):
        self.params = adapters
        self.optimizer = optimizer
        self.generator = generator
        self.losses = losses
        if self.source is None:
            return
        with safe_open(str(self.source), framework="pt", device="cpu") as f:
            meta = f.metadata() or {}
            if meta.get("format") != "ssui.adamw.v1" or meta.get("fingerprint") != self.fingerprint:
                raise ValueError("检查点不兼容，请检查底模、训练参数、图片和标注")
            self.start = int(meta["step"])
            if not 0 < self.start < steps or json.loads(meta["names"]) != list(adapters):
                raise ValueError("Checkpoint step or model topology mismatch")
            losses.extend(json.loads(meta["losses"]))
            if len(losses) != self.start:
                raise ValueError("Invalid checkpoint loss history")
            with torch.no_grad():
                for name, param in adapters.items():
                    param.copy_(f.get_tensor(name))
                    state = optimizer.state[param]
                    for key in ("exp_avg", "exp_avg_sq"):
                        state[key] = f.get_tensor(key + "." + name).to(param.device)
                    state["step"] = torch.tensor(float(self.start), device="cpu")
            generator.set_state(f.get_tensor("generator"))
            torch.set_rng_state(f.get_tensor("cpu_rng"))
            if "device_rng" in f.keys():
                torch.cuda.set_rng_state(f.get_tensor("device_rng"))

    def save(self):
        step = len(self.losses)
        dest = self.path.with_name(self.path.name.replace("{step}", str(step)))
        temp = dest.with_suffix(".tmp")
        tensors = {"generator": self.generator.get_state(), "cpu_rng": torch.get_rng_state()}
        if next(iter(self.params.values())).is_cuda:
            tensors["device_rng"] = torch.cuda.get_rng_state()
        tensors.update(getattr(self, "extra", {}))
        for name, param in self.params.items():
            tensors[name] = param.detach().cpu()
            for key in ("exp_avg", "exp_avg_sq"):
                tensors[key + "." + name] = self.optimizer.state[param][key].detach().cpu()
        save_file(tensors, str(temp), metadata=dict(
            format="ssui.adamw.v1", fingerprint=self.fingerprint, step=str(step),
            names=json.dumps(list(self.params)), losses=json.dumps(self.losses)))
        temp.replace(dest)
