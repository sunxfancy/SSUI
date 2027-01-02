"""Opt-in local checkpoints. Exercise the same loaders and sampling nodes as desktop."""
import importlib
import os
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]


@unittest.skipUnless(os.getenv("SSUI_SD1_CHECKPOINT"), "local image integration")
class AdapterReal(unittest.TestCase):
    def check_family(self, family, checkpoint, control, ip):
        import faulthandler
        faulthandler.dump_traceback_later(90, repeat=True)
        self.addCleanup(faulthandler.cancel_dump_traceback_later)
        import torch
        from PIL import Image
        from ssui import Prompt
        from ssui.config import SSUIConfig
        sys.path.insert(0, str(ROOT / "extensions/Image"))
        self.addCleanup(sys.path.pop, 0)
        module = importlib.import_module("ssui_image." + family)
        from ssui_image.Training import Training
        from unittest.mock import patch
        import runpy
        from server.adapter_info import adapter_info
        def node(name):
            return getattr(module, family + name)
        files = ROOT / "build/adapter-models"
        out = ROOT / "build/adapter-real" / family
        out.mkdir(parents=True, exist_ok=True)
        reference = Path(os.getenv("SSUI_ADAPTER_REFERENCE", ROOT / "build/lora-comparison/base.png"))
        data = out / "dataset"
        data.mkdir(exist_ok=True)
        with Image.open(reference) as img:
            img.save(data / "lighthouse.png")
        (data / "lighthouse.txt").write_text("lighthouse on a cliff", encoding="utf8")
        cfg = SSUIConfig()
        model = node("Model").load(str(checkpoint))
        prompt = Prompt("coaststyle, a lighthouse on a rocky coast, warm light")
        negative = Prompt("blurry")
        size = int(os.getenv("ADAPTER_SIZE", "512"))
        def render(label, m=model, **kwargs):
            pos, neg = node("Clip")(cfg("clip"), m, prompt, negative)
            cfg("latent")["width"] = size
            cfg("latent")["height"] = size
            latent = node("Latent")(cfg("latent"))
            cfg("denoise")["seed"] = 1234
            cfg("denoise")["steps"] = 10
            result = node("Denoise")(cfg("denoise"), m, latent, pos, neg, **kwargs)
            self.assertTrue(torch.isfinite(result.tensor.tensor).all())
            image = node("LatentDecode")(cfg("decode"), m, result)._image
            image.save(out / (label + ".png"))
            self.assertGreater(len(set(image.convert("L").getdata())), 32)
            return image.tobytes()
        adapted = None
        if os.getenv("ADAPTER_CASE", "all") in ("all", "train"):
            import uuid
            name = "coast-" + uuid.uuid4().hex[:8]
            options = Training.load(str(data), name, "coaststyle", steps=int(os.getenv("ADAPTER_STEPS", "4")),
                                    rank=4, resolution=int(os.getenv("TRAIN_SIZE", "256")), lr=.0005)
            wf = runpy.run_path(str(ROOT / "desktop/src-tauri/workflow/image-generation" /
                                    ("workflow-" + family.lower() + ".py")))
            with patch.dict(os.environ, {"SSUI_MODEL_DIR": str(out)}):
                preview = wf["trainLora"](model, options)
                path = out / "lora" / (name + ".safetensors")
                self.assertTrue(path.is_file())
                self.assertEqual(preview._image.size, (768, 768) if family == "SDXL" else (512, 512))
                with Image.open(path.with_suffix(".preview.png")) as saved:
                    self.assertTrue(preview._image.tobytes() == saved.tobytes())

            print("trained", path)
            info = adapter_info(path)
            self.assertEqual(info["triggers"], ["coaststyle"])
            self.assertTrue(info["preview"])
            adapted = node("MergeLora")(cfg("merge"), model, [node("Lora").load_one(str(path))])
        base = render("base")
        if os.getenv("ADAPTER_CASE", "all") in ("all", "control"):
            guide = node("ControlNet").load(str(files / control), str(reference), preprocess="canny",
                                           weight=.8, begin_step_percent=0., end_step_percent=.8)
            guide.image.save(out / "edges.png")
            controlled = render("control", control=guide)
            self.assertFalse(base == controlled)
        if os.getenv("ADAPTER_CASE", "all") in ("all", "ip"):
            adapter = node("IPAdapter").load(str(files / "h94/IP-Adapter" / ip),
                        str(files / "h94/IP-Adapter/models/image_encoder"), str(reference), weight=.7)
            referenced = render("reference", ip_adapter=adapter)
            self.assertFalse(base == referenced)
            if os.getenv("ADAPTER_CASE", "all") == "all":
                both = render("combined", control=guide, ip_adapter=adapter)
                self.assertEqual(len({base, both, controlled, referenced}), 4)
        if adapted is not None:
            trained = render("trained", adapted)
            self.assertFalse(base == trained)
            if os.getenv("ADAPTER_CASE", "all") == "all":
                stacked = render("stacked", adapted, control=guide, ip_adapter=adapter)
                self.assertEqual(len({stacked, trained, both, base}), 4)
        self.assertTrue(base == render("restored"))

    def test_sd1(self):
        self.check_family("SD1", os.environ["SSUI_SD1_CHECKPOINT"],
                          "lllyasviel/control_v11p_sd15_canny", "models/ip-adapter_sd15.safetensors")

    def test_sdxl(self):
        self.check_family("SDXL", ROOT / "build/adapter-models/stabilityai/stable-diffusion-xl-base-1.0/sd_xl_base_1.0.safetensors",
                          "diffusers/controlnet-canny-sdxl-1.0", "sdxl_models/ip-adapter_sdxl_vit-h.safetensors")

    def test_flux_blocks(self):
        from types import SimpleNamespace
        import torch
        from transformers import CLIPImageProcessor
        from backend.flux.extensions.xlabs_controlnet_extension import XLabsControlNetExtension
        from backend.flux.extensions.xlabs_ip_adapter_extension import XLabsIPAdapterExtension
        sys.path.insert(0, str(ROOT / "extensions/Image"))
        self.addCleanup(sys.path.pop, 0)
        from ssui_image.Flux import FluxControlNet, FluxIPAdapter

        files = ROOT / "build/adapter-models"
        image = str(os.getenv("SSUI_ADAPTER_REFERENCE", ROOT / "build/lora-comparison/base.png"))
        guide = FluxControlNet.load(str(files / "XLabs-AI/flux-controlnet-canny-v3/flux-canny-controlnet-v3.safetensors"),
                                    image, preprocess="canny")
        ref = FluxIPAdapter.load(str(files / "XLabs-AI/flux-ip-adapter/ip_adapter.safetensors"),
                                  str(files / "openai/clip-vit-large-patch14"), image)
        device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        dtype = torch.bfloat16 if device.type == "cuda" else torch.float32
        def zeros(*shape):
            return torch.zeros(*shape, device=device, dtype=dtype)

        with torch.inference_mode(), guide.to_api_field().control_model as model:
            control = XLabsControlNetExtension.from_controlnet_image(
                model.to(device, dtype), guide.image, 16, 16, dtype, device, "just_resize", 1., 0., .5)
            result = control.run_controlnet(0, 4, zeros(1,64,64), zeros(1,64,3), zeros(1,8,4096),
                                             zeros(1,8,3), zeros(1,768), zeros(1), zeros(1))
            self.assertTrue(torch.isfinite(result.double_block_residuals[0]).all())
            self.assertGreater(result.double_block_residuals[0].abs().max(), 0)
        with torch.inference_mode():
            pixels = CLIPImageProcessor()(images=[ref.image], return_tensors="pt").pixel_values
            embeds = ref.encoder(device,dtype)(pixels.to(device,dtype)).image_embeds
            adapter = XLabsIPAdapterExtension(ref.flux_model(device,dtype), embeds, .75, 0., .5)
            adapter.run_image_proj(dtype)
            inputs = (4, 0, SimpleNamespace(num_heads=24), zeros(1,24,64,128), zeros(1,64,3072))
            active = adapter.run_ip_adapter(0, *inputs)
            self.assertTrue(torch.isfinite(active).all())
            self.assertGreater(active.abs().max(), 0)
            self.assertEqual(adapter.run_ip_adapter(2, *inputs).abs().max(), 0)
