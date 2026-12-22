import json
import tempfile
import unittest
from pathlib import Path

import torch
from PIL import Image
from safetensors.torch import save_file


class AdapterTools(unittest.TestCase):
    def setUp(self):
        build = Path(__file__).parent.parent / "build"
        build.mkdir(exist_ok=True)
        tmp = tempfile.TemporaryDirectory(dir=build)
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_metadata_and_preview(self):
        from server.adapter_info import adapter_info
        path = self.root / "sample.safetensors"
        save_file({"a": torch.ones(2)}, str(path), metadata={
            "ss_tag_frequency": json.dumps({"train": {"ocean": 3, "sky": 10}}),
            "modelspec.trigger_phrase": "sea art, ocean, ocean", "ss_network_dim": "4"})
        Image.new("RGB", (500, 300), "red").save(path.with_suffix(".preview.png"))
        result = adapter_info(path)
        self.assertEqual(result["triggers"], ["sea art", "ocean"])
        self.assertEqual(result["tags"], ["sky", "ocean"])
        self.assertTrue(result["preview"].startswith("data:image/jpeg;base64,"))
        self.assertEqual(result["rank"], "4")
        second = self.root / "community.safetensors"
        save_file({"a": torch.ones(1)}, str(second))
        second.with_suffix(".civitai.info").write_text(json.dumps({"trainedWords":["reef","kelp"]}))
        self.assertEqual(adapter_info(second)["triggers"], ["reef", "kelp"])
        path.with_suffix(".preview.png").write_bytes(b"invalid")
        self.assertIsNone(adapter_info(path)["preview"])

    def test_dataset_and_training(self):
        from backend.lora_training import dataset, train_layers
        Image.new("RGB", (80, 100)).save(self.root / "example.png")
        (self.root / "example.txt").write_text("ocean", encoding="utf8")
        self.assertEqual(dataset(self.root, "seastyle")[0][1], "seastyle, ocean")
        net = torch.nn.Module()
        net.attn2 = torch.nn.Module()
        net.attn2.to_v = torch.nn.Linear(4, 3)
        before = net.attn2.to_v.weight.detach().clone()
        def loss(step):
            return net.attn2.to_v(torch.ones(1,4)).square().mean()
        weights, losses = train_layers(net, loss, steps=3, rank=2, lr=.01, seed=42)
        self.assertEqual(len(losses), 3)
        self.assertGreater(weights["lora_unet_attn2_to_v.lora_up.weight"].abs().sum(), 0)
        torch.testing.assert_close(before, net.attn2.to_v.weight)
        self.assertTrue(net.attn2.to_v.weight.requires_grad)
        self.assertFalse(net.attn2.to_v._forward_hooks)
        with self.assertRaises(ValueError):
            train_layers(net, lambda step: loss(step) * float("nan"), steps=1, rank=2, lr=.01, seed=42)
        self.assertFalse(net.attn2.to_v._forward_hooks)
        self.assertTrue(net.attn2.to_v.weight.requires_grad)

    def test_controls(self):
        from backend.image_adapters import control_image, validate_range
        path = self.root / "guide.png"
        img = Image.new("RGB", (128,128))
        img.paste("white", (32,32,96,96))
        img.save(path)
        edges = control_image(path, "canny")
        self.assertEqual(edges.mode, "RGB")
        self.assertEqual(edges.getpixel((64,64)), (0,0,0))
        self.assertIsNotNone(edges.getbbox())
        for values in [(1,.7,.3), (float("nan"),0,1), (1,0,1.1)]:
            with self.assertRaises(ValueError):
                validate_range(*values)

    def test_trained_discovery_is_scoped(self):
        import os
        from unittest.mock import patch
        from fastapi import FastAPI
        from fastapi.testclient import TestClient
        from types import SimpleNamespace
        from server.routes.model_routes import router
        app = FastAPI()
        app.include_router(router)
        app.state.config_service = SimpleNamespace(get_installed_models=lambda: [])
        root = self.root / "lora"
        root.mkdir()
        with patch.dict(os.environ, {"SSUI_MODEL_DIR": str(self.root)}), TestClient(app) as client:
            file = root / "demo.safetensors"
            outside = self.root / "private.safetensors"
            for target in [file, outside]:
                save_file({"a":torch.ones(1)}, str(target), metadata={
                    "ss_base_model_version":"sdxl", "modelspec.trigger_phrase":"coast"})
            models = client.get("/api/available_models").json()
            self.assertEqual(models[0]["path"], str(file))
            self.assertEqual(models[0]["base_model"], "sdxl")
            self.assertEqual(client.get("/api/adapter-info", params={"path":str(file)}).json()["triggers"], ["coast"])
            self.assertEqual(client.get("/api/adapter-info", params={"path":str(outside)}).status_code, 404)

    def test_workflows_prepare(self):
        from ss_executor.loader import SSLoader
        from server.script_service import ScriptService
        from tests.utils import add_extension_paths
        add_extension_paths()
        root = Path(__file__).resolve().parents[1]
        for subdir in ("desktop/src-tauri/workflow/image-generation", "desktop/src-tauri/workflow/canvas-drawing", "examples/basic"):
            for family in ("sd1", "sdxl", "flux"):
                loader = SSLoader()
                path = str(root / subdir / ("workflow-" + family + ".py"))
                functions = ScriptService(None).get_script_functions(path)
                self.assertIn("IPAdapter", functions["txt2imgWithRef"].params["reference"])
                if family != "flux" and "canvas" not in subdir:
                    self.assertEqual(functions["trainLora"].params["options"], "ssui_image.Training.Training")
                loader.load(path)
                loader.Execute()
                for name in ("txt2imgWithRef", "txt2imgWithControlNet", "txt2imgWithLora", "txt2imgControlled"):
                    with self.subTest(name=name, family=family, subdir=subdir):
                        self.assertIn("Denoise", loader.GetConfig(name))
                if family != "flux" and "canvas" not in subdir:
                    self.assertIn("Train LoRA", loader.GetConfig("trainLora"))
