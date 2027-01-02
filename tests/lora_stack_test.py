import ast
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

from backend import lora


class StackTests(unittest.TestCase):
    def test_stack(self):
        self.assertEqual(lora.adapter_pairs([" a ", "", "b", "c"], [-1, 1, 0, .3]), [("a", -1), ("c", .3)])
        for bad in ([1], [1, float("nan")]):
            with self.assertRaises(ValueError):
                lora.adapter_pairs(["a", "b"], bad)

    def test_preflight(self):
        pipe = Mock()
        with self.assertRaises(FileNotFoundError):
            lora.apply_diffusers_lora(pipe, [__file__, "missing"], [1, 1])
        pipe.load_lora_weights.assert_not_called()

    def test_branches(self):
        base = SimpleNamespace(unet=SimpleNamespace(loras=[]), clip=SimpleNamespace(loras=[]))
        stack = [object(), object()]
        result = lora.with_loras(base, stack, "unet", "clip")
        for key in ("unet", "clip"):
            self.assertEqual(getattr(base, key).loras, [])
            self.assertEqual(getattr(result, key).loras, stack)

    def test_desktop_comparison(self):
        root = Path(__file__).resolve().parents[1] / "desktop/src-tauri/workflow"
        for directory in ("canvas-drawing", "image-generation"):
            for prefix in ("SD1", "SDXL", "Flux"):
                path = root / directory / f"workflow-{prefix.lower()}.py"
                with self.subTest(path=path):
                    node = next(n for n in ast.parse(path.read_text(encoding="utf8")).body
                                if getattr(n, "name", "") == "txt2imgWithLora")
                    node.decorator_list = []
                    merge = Mock(return_value="adapted")
                    env = {"config": str, prefix+"MergeLora": merge,
                           prefix+"Clip": lambda c,m,p,n: (m+p, m+n),
                           prefix+"Latent": lambda c: "latent",
                           prefix+"Denoise": lambda c,m,z,p,n: (m,z,p,n),
                           prefix+"LatentDecode": lambda c,m,z: (m,z)}
                    exec("from __future__ import annotations\n" + ast.unparse(node), env)
                    images = env["txt2imgWithLora"]("base", [1, 2], "+", "-")
                    merge.assert_called_once_with("Apply Lora", "base", [1, 2])
                    self.assertEqual(images, tuple((m,(m,"latent",m+"+",m+"-")) for m in ("base","adapted")))

    def test_image_loaders(self):
        import importlib
        import sys
        from unittest.mock import patch
        with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "extensions/Image"), *sys.path]):
            for family, loader, count, key in [
                ("SD1", "load_model", 3, "unet"), ("SDXL", "load_sdxl_model", 4, "unet"),
                ("Flux", "load_flux_model", 4, "transformer")
            ]:
                module = importlib.import_module("ssui_image." + family)
                parts = [SimpleNamespace(loras=[]) for _ in range(count)]
                args = ["base"] * (4 if family == "Flux" else 1)
                with patch.object(module, loader, return_value=parts), patch.object(module, "getModelLoader"), patch.object(module, "load_lora"):
                    model = getattr(module, family+"Model").load(*args, lora_path=[__file__]*2, lora_weight=[1, -.25])
                    self.assertEqual([item.weight for item in getattr(model,key).loras], [1, -.25])
                    self.assertFalse(parts[0].loras)

    def test_encoder_restoration(self):
        import torch
        from backend.patches.layers.lora_layer import LoRALayer
        from backend.patches.model_patch_raw import ModelPatchRaw
        encoder = torch.nn.Sequential(torch.nn.Linear(2, 2, bias=False))
        before = encoder[0].weight.detach().clone()
        layer = LoRALayer(torch.ones(2,1), None, torch.ones(1,2), None, None)
        raw = ModelPatchRaw({"lora_te1_0": layer})
        loaded = SimpleNamespace(model=raw)
        items = [SimpleNamespace(lora=SimpleNamespace(lora=loaded), weight=w) for w in (1, -.25)]
        with lora.encoder_patches(encoder, items, "lora_te1_", None):
            torch.testing.assert_close(encoder[0].weight, before + .75)
        torch.testing.assert_close(encoder[0].weight, before)

    def test_ltx_cli(self):
        from tests.workflow_quantization_test import load_adapter
        ltx = load_adapter("extensions/Video/ssui_video/LTX2.py", {})
        adapters = ltx.LTXAdapters.load([__file__, "absent", __file__], [1, 0, -.25])
        self.assertEqual(adapters.args, ["--lora", __file__, "1", "--lora", __file__, "-0.25"])
        self.assertEqual(ltx.LTXAdapters.load().args, [])
