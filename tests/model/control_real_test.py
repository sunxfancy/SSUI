"""Opt-in local checkpoints. Exercise the same loaders and sampling nodes as desktop."""
import importlib
import os
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[2]


@unittest.skipUnless(os.getenv("SSUI_ADAPTER_MODELS"), "local image integration")
class ControlReal(unittest.TestCase):
    def check_family(self, family, checkpoint, control):
        import faulthandler
        faulthandler.dump_traceback_later(90, repeat=True)
        self.addCleanup(faulthandler.cancel_dump_traceback_later)
        import torch
        from ssui import Prompt
        from ssui.config import SSUIConfig
        module = importlib.import_module("ssui_image." + family)
        def node(name):
            return getattr(module, family + name)
        files = Path(os.environ["SSUI_ADAPTER_MODELS"])
        out = ROOT / "output/cn" / family
        out.mkdir(parents=True, exist_ok=True)
        reference = Path(os.getenv("SSUI_ADAPTER_REFERENCE", ROOT / "build/lora-comparison/base.png"))
        cfg = SSUIConfig()
        model = node("Model").load(str(checkpoint))
        prompt = Prompt("coaststyle, a lighthouse on a rocky coast, warm light")
        negative = Prompt("blurry")
        size = int(os.getenv("ADAPTER_SIZE", "1024" if family == "SDXL" else "512"))
        def render(label, m=model, **kwargs):
            pos, neg = node("Clip")(cfg("clip"), m, prompt, negative)
            cfg("latent")["width"] = size
            cfg("latent")["height"] = size
            latent = node("Latent")(cfg("latent"))
            cfg("denoise")["seed"] = 1234
            cfg("denoise")["steps"] = 20 if family == "SDXL" else 10
            result = node("Denoise")(cfg("denoise"), m, latent, pos, neg, **kwargs)
            self.assertTrue(torch.isfinite(result.tensor.tensor).all())
            image = node("LatentDecode")(cfg("decode"), m, result)._image
            image.save(out / (label + ".png"))
            self.assertEqual(image.size, (size, size))
            self.assertGreater(len(set(image.convert("L").getdata())), 32)
            return image.tobytes()
        base = render("base")
        with self.subTest(family=family):
            guide = node("ControlNet").load(str(files / control), str(reference), preprocess="canny",
                                           weight=.8, begin_step_percent=0., end_step_percent=.8)
            guide.image.save(out / "edges.png")
            controlled = render("control", control=guide)
            self.assertFalse(base == controlled)
            guides = node("ControlNet").load_many([
                dict(path=str(files / control), image_path=str(reference), preprocess="canny",
                     weight=w, end_step_percent=.8) for w in (.8, .35)
            ])
            self.assertFalse(controlled == render("stack", control=guides))

    @unittest.skipUnless(os.getenv("SSUI_SD1_CHECKPOINT"), "SD1 checkpoint required")
    def test_sd1(self):
        self.check_family("SD1", os.environ["SSUI_SD1_CHECKPOINT"],
                          "lllyasviel/control_v11p_sd15_canny")

    def test_sdxl(self):
        self.check_family("SDXL", Path(os.environ["SSUI_ADAPTER_MODELS"]) / "stabilityai/stable-diffusion-xl-base-1.0/sd_xl_base_1.0.safetensors",
                          "diffusers/controlnet-canny-sdxl-1.0")

    def test_flux_blocks(self):
        import torch
        from contextlib import ExitStack
        from ssui_image.api.denoise import _prep_controlnet_extensions
        from ssui_image.Flux import FluxControlNet

        files = Path(os.environ["SSUI_ADAPTER_MODELS"])
        image = str(os.getenv("SSUI_ADAPTER_REFERENCE", ROOT / "build/lora-comparison/base.png"))
        guide = FluxControlNet.load(str(files / "XLabs-AI/flux-controlnet-canny-v3/flux-canny-controlnet-v3.safetensors"),
                                    image, preprocess="canny")
        device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        dtype = torch.bfloat16 if device.type == "cuda" else torch.float32
        def zeros(*shape):
            return torch.zeros(*shape, device=device, dtype=dtype)

        guide.end_step_percent = .5
        with torch.inference_mode(), ExitStack() as stack:
            control, = _prep_controlnet_extensions(stack, guide.to_api_field(), None, 16, 16, dtype, device)
            self.assertEqual(control._get_weight(2, 4), 0)
            result = control.run_controlnet(0, 4, zeros(1,64,64), zeros(1,64,3), zeros(1,8,4096),
                                             zeros(1,8,3), zeros(1,768), zeros(1), zeros(1))
            self.assertTrue(torch.isfinite(result.double_block_residuals[0]).all())
            self.assertGreater(result.double_block_residuals[0].abs().max(), 0)


@unittest.skipUnless(os.getenv("SSUI_CONTROL_REFERENCE"), "requires a photo of a person and local annotator weights")
class ControlAnnotatorReal(unittest.TestCase):
    def test_neural_previews(self):
        from io import BytesIO
        import shutil
        import tempfile
        from PIL import Image, ImageStat
        from backend.control_image import control_image
        from server.routes.file_routes import controlnet_preview

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "ssproject.yaml").touch()
            (root / "input").mkdir()
            source = root / "input" / "person.png"
            shutil.copyfile(os.environ["SSUI_CONTROL_REFERENCE"], source)
            for mode in ("openpose", "openpose_full", "depth", "hed"):
                with self.subTest(mode=mode):
                    result = control_image(source, mode)
                    self.assertEqual(result.mode, "RGB")
                    self.assertGreater(max(ImageStat.Stat(result).stddev), 1)
                    response = controlnet_preview(str(source), mode, str(root / "workflow.py"))
                    result.thumbnail((768, 768))
                    with Image.open(BytesIO(response.body)) as preview:
                        self.assertEqual(result.size, preview.size)
                        self.assertTrue(result.tobytes() == preview.tobytes())

class TinyControlNetworks(unittest.TestCase):
    def test_local_forward(self):
        import tempfile
        import torch
        from diffusers import SD3ControlNetModel, QwenImageControlNetModel
        for qwen in (False, True):
            with self.subTest(qwen=qwen), tempfile.TemporaryDirectory() as tmp:
                common = dict(num_layers=2, attention_head_dim=16, num_attention_heads=2, joint_attention_dim=32)
                if qwen:
                    net = QwenImageControlNetModel(**common, axes_dims_rope=(4, 6, 6))
                    latent = torch.randn(1, 16, 64)
                    args = dict(img_shapes=[[(1, 4, 4)]])
                else:
                    net = SD3ControlNetModel(**common, caption_projection_dim=32, pooled_projection_dim=32,
                                            sample_size=8, pos_embed_max_size=8)
                    latent = torch.randn(1, 16, 8, 8)
                    args = dict(pooled_projections=torch.randn(1, 32))
                net.save_pretrained(tmp)
                net = type(net).from_pretrained(tmp, local_files_only=True)
                with torch.inference_mode():
                    blocks = net(hidden_states=latent, controlnet_cond=torch.randn_like(latent),
                                 encoder_hidden_states=torch.randn(1, 4, 32), timestep=torch.ones(1),
                                 return_dict=False, **args)
                if not qwen:
                    blocks = blocks[0]
                self.assertEqual(len(blocks), 2)
                self.assertTrue(all(torch.isfinite(t).all() for t in blocks))

    def test_qwen_gguf(self):
        import tempfile
        import gguf
        import torch
        from diffusers import QwenImageTransformer2DModel
        from ssui_image.PipelineControl import QwenBaseModel

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "model_index.json").write_text("{}")
            model = QwenImageTransformer2DModel(
                num_layers=2, attention_head_dim=16, num_attention_heads=2,
                joint_attention_dim=32, axes_dims_rope=(4, 6, 6))
            model.save_config(root / "transformer")
            file = root / "test.gguf"
            writer = gguf.GGUFWriter(str(file), "qwen_image")
            for name, tensor in model.state_dict().items():
                quant = gguf.GGMLQuantizationType.F32
                data = tensor.numpy()
                if name == "img_in.weight":
                    quant = gguf.GGMLQuantizationType.Q4_0
                    data = gguf.quantize(data, quant)
                writer.add_tensor(name, data, raw_dtype=quant)
            writer.write_header_to_file()
            writer.write_kv_data_to_file()
            writer.write_tensors_to_file()
            writer.close()
            loaded = QwenBaseModel.load(tmp, str(file)).load_transformer(torch.float32)
            self.assertEqual(loaded.img_in.weight.quant_type, gguf.GGMLQuantizationType.Q4_0)
            with torch.inference_mode():
                output = loaded(hidden_states=torch.randn(1, 16, 64), timestep=torch.ones(1),
                                encoder_hidden_states=torch.randn(1, 4, 32), img_shapes=[[(1, 4, 4)]])
                self.assertTrue(torch.isfinite(output.sample).all())

    def test_tiny_pipelines(self):
        """Exercise real diffusion, ControlNet and VAE code with synthetic embeddings."""
        import torch
        import diffusers as d
        from PIL import Image
        from diffusers.models.controlnets.controlnet_sd3 import SD3MultiControlNetModel
        from diffusers.models.controlnets.controlnet_qwenimage import QwenImageMultiControlNetModel

        for qwen in (False, True):
            with self.subTest(qwen=qwen):
                common = dict(num_layers=2, attention_head_dim=16, num_attention_heads=2, joint_attention_dim=32)
                shared = dict(scheduler=d.FlowMatchEulerDiscreteScheduler(), text_encoder=None, tokenizer=None)
                if qwen:
                    common.update(axes_dims_rope=(4, 6, 6))
                    net = d.QwenImageControlNetModel(**common)
                    pipe = d.QwenImageControlNetPipeline(
                        transformer=d.QwenImageTransformer2DModel(**common),
                        vae=d.AutoencoderKLQwenImage(base_dim=16, num_res_blocks=1),
                        controlnet=QwenImageMultiControlNetModel([net]), **shared)
                    args = dict(true_cfg_scale=1., prompt_embeds_mask=torch.ones(1, 4, dtype=torch.long))
                else:
                    common.update(caption_projection_dim=32, pooled_projection_dim=32,
                                  sample_size=8, pos_embed_max_size=8)
                    net = d.SD3ControlNetModel(**common)
                    pipe = d.StableDiffusion3ControlNetPipeline(
                        transformer=d.SD3Transformer2DModel(**common),
                        vae=d.AutoencoderKL(block_out_channels=(16, 16, 16, 16), norm_num_groups=4,
                            down_block_types=("DownEncoderBlock2D",) * 4, up_block_types=("UpDecoderBlock2D",) * 4,
                            latent_channels=16, shift_factor=0., scaling_factor=1.),
                        text_encoder_2=None, text_encoder_3=None, tokenizer_2=None, tokenizer_3=None,
                        controlnet=SD3MultiControlNetModel([net, net]), **shared)
                    args = dict(guidance_scale=1., pooled_prompt_embeds=torch.randn(1, 32))
                result = pipe(prompt_embeds=torch.randn(1, 4, 32), height=64, width=64,
                              num_inference_steps=2, control_image=[Image.new("RGB", (64, 64))] * 2,
                              controlnet_conditioning_scale=[.8, .5], control_guidance_start=[0., 0.],
                              control_guidance_end=[1., .5], **args)
                self.assertEqual(result.images[0].size, (64, 64))


@unittest.skipUnless(os.getenv("SSUI_CONTROL_MATRIX"), "set SSUI_CONTROL_MATRIX to a local JSON manifest")
class CrossModelControl(unittest.TestCase):
    def test_matrix(self):
        import json
        import torch
        from ssui import Prompt
        from ssui.config import SSUIConfig

        spec = json.loads(Path(os.environ["SSUI_CONTROL_MATRIX"]).read_text(encoding="utf-8"))
        family = spec["family"]
        self.assertIn(family, ("SD1", "SDXL"))
        module = importlib.import_module("ssui_image." + family)

        def node(name):
            return getattr(module, family + name)

        out = Path(spec["output"])
        out.mkdir(parents=True, exist_ok=True)
        model = node("Model").load(spec["checkpoint"])
        cfg = SSUIConfig()
        pos, neg = node("Clip")(cfg("clip"), model, Prompt(spec["prompt"]), Prompt(spec["negative"]))
        cfg("latent")["width"] = cfg("latent")["height"] = spec["size"]
        for key in ("seed", "steps", "scheduler", "CFG"):
            cfg("denoise")[key] = spec[key]
        controls = {}
        for name, item in spec["controls"].items():
            controls[name] = node("ControlNet").load(**item, image_path=spec["reference"])
            controls[name].image.save(out / (name + "-map.png"))
        for label, names in spec["runs"].items():
            with self.subTest(label=label):
                selected = [controls[name] for name in names]
                guide = selected[0] if len(selected) == 1 else selected or None
                latent = node("Latent")(cfg("latent"))
                result = node("Denoise")(cfg("denoise"), model, latent, pos, neg, control=guide)
                self.assertTrue(torch.isfinite(result.tensor.tensor).all())
                image = node("LatentDecode")(cfg("decode"), model, result)._image
                self.assertEqual(image.size, (spec["size"], spec["size"]))
                self.assertGreater(len(set(image.convert("L").getdata())), 32)
                image.save(out / (label + ".png"))


@unittest.skipUnless(os.getenv("SSUI_DIFFUSERS_CONTROL"), "requires local SD3.5 or Qwen ControlNet weights")
class DiffusersControlReal(unittest.TestCase):
    def test_control_forward(self):
        """Only the trained control branch. Input embeddings and latents are synthetic."""
        import json
        import torch
        from diffusers import SD3ControlNetModel, QwenImageControlNetModel

        folder = Path(os.environ["SSUI_DIFFUSERS_CONTROL"])
        cls = json.loads((folder / "config.json").read_text())["_class_name"]
        network = {"SD3ControlNetModel": SD3ControlNetModel, "QwenImageControlNetModel": QwenImageControlNetModel}[cls]
        device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        dtype = torch.bfloat16 if device.type == "cuda" else torch.float32
        net = network.from_pretrained(folder, local_files_only=True, torch_dtype=dtype,
                                      use_safetensors=True).to(device).eval()
        cfg = net.config
        rng = torch.Generator(device="cpu").manual_seed(72015)

        def noise(*shape):
            return torch.randn(*shape, generator=rng).to(device, dtype)

        if network is QwenImageControlNetModel:
            sample = noise(1, 16, cfg.in_channels)
            cond = noise(1, 16, cfg.in_channels + cfg.extra_condition_channels)
            args = dict(img_shapes=[[(1, 4, 4)]], encoder_hidden_states=noise(1, 8, cfg.joint_attention_dim))
        else:
            sample = (noise(1, cfg.in_channels, 8, 8) if net.pos_embed is not None
                      else noise(1, 16, cfg.num_attention_heads * cfg.attention_head_dim))
            cond = noise(1, cfg.in_channels + cfg.extra_conditioning_channels, 8, 8)
            args = dict(pooled_projections=noise(1, cfg.pooled_projection_dim))
            if net.context_embedder is not None:
                args["encoder_hidden_states"] = noise(1, 8, cfg.joint_attention_dim)
        with torch.inference_mode():
            def run(condition):
                output = net(hidden_states=sample, controlnet_cond=condition, timestep=torch.ones(1, device=device),
                           return_dict=False, **args)
                return output if network is QwenImageControlNetModel else output[0]
            active = run(cond)
            neutral = run(torch.zeros_like(cond))
            self.assertTrue(active and all(torch.isfinite(t).all() for t in active))
            change = max((a - b).abs().max().item() for a, b in zip(active, neutral, strict=True))
            print(cls, "blocks", len(active), "max delta", change)
            self.assertGreater(change, 0)

@unittest.skipUnless(os.getenv("SSUI_QWEN_GGUF"), "requires local Qwen Image GGUF and Union")
class QwenControlReal(unittest.TestCase):
    def test_reload(self):
        import torch
        from ssui import Prompt
        from ssui.config import SSUIConfig
        from ssui_image import PipelineControl as api

        models = Path(os.getenv("SSUI_MODEL_DIR", ROOT / "models"))
        model = api.QwenBaseModel.load(models / "Qwen/Qwen-Image", os.environ["SSUI_QWEN_GGUF"])
        source = os.getenv("SSUI_ADAPTER_REFERENCE", ROOT / "output/cn/desktop/source.png")
        config = SSUIConfig()("Denoise")
        config["width"] = config["height"] = 512
        config["steps"] = 2
        config["seed"] = 72015
        controls = [api.QwenControlNet.load(models / "InstantX/Qwen-Image-ControlNet-Union",
                                            str(source), preprocess=mode, weight=w)
                    for mode, w in [("openpose", .9), ("depth", .55), ("hed", .45)]]
        import psutil
        process = psutil.Process()
        initial = process.memory_info()
        for count in (1, 3, 1):
            result = api.generate(config, model, controls[:count], Prompt("a woman in red"), Prompt("blur"))
            self.assertEqual(result._image.size, (512, 512))
            memory = process.memory_info()
            print("Reload", process.pid, count, "GPU allocated MiB", torch.cuda.memory_allocated() >> 20,
                  "RSS MiB", memory.rss >> 20, "private MiB", getattr(memory, "private", 0) >> 20, flush=True)
            if api._isolate_qwen():
                self.assertLess(memory.private - initial.private, 2 * 1024 ** 3)

    def test_single(self):
        self._compare(["base", "pose", "depth", "hed", "canny"])

    def test_stack(self):
        self._compare(["pose-depth", "triple"])

    def _compare(self, labels):
        from ssui import Prompt
        from ssui_image import PipelineControl as api

        models = Path(os.getenv("SSUI_MODEL_DIR", ROOT / "models"))
        model = api.QwenBaseModel.load(models / "Qwen/Qwen-Image", os.environ["SSUI_QWEN_GGUF"])
        out = ROOT / "output/cn/cross/qwen"
        out.mkdir(parents=True, exist_ok=True)
        source = os.getenv("SSUI_ADAPTER_REFERENCE", ROOT / "output/cn/desktop/source.png")
        config = dict(width=512, height=512, steps=30, guidance=4., seed=72015)
        positive = Prompt("cinematic photograph of a woman in a red leather jacket, mountain landscape, "
                          "pine trees, blue hour, dramatic rim lighting, professional photography")
        negative = Prompt("cropped, blurry, extra limbs, bad anatomy, text, watermark")
        guides = {}
        maps = {}
        for name, mode, weight in [("base", "canny", 0.), ("pose", "openpose", .9),
                                   ("depth", "depth", .55), ("hed", "hed", .45), ("canny", "canny", .8)]:
            guides[name] = api.QwenControlNet.load(models / "InstantX/Qwen-Image-ControlNet-Union",
                                                   str(source), preprocess=mode, weight=weight)
            maps[name] = guides[name].prepare((512, 512))
        pipe = None
        results = {}
        for label in labels:
            names = ["pose", "depth", "hed"] if label == "triple" else label.split("-")
            controls = [guides[n] for n in names]
            if pipe is None:
                pipe = api._load_pipeline(model, controls)
                self.addCleanup(api._release_memory)
                self.addCleanup(pipe.remove_all_hooks)
            print("Rendering", label, flush=True)
            image = api._render(pipe, True, config, controls, [maps[n] for n in names], positive, negative)._image
            image.save(out / (label + ".png"))
            self.assertEqual(image.size, (512, 512))
            self.assertGreater(len(set(image.convert("L").getdata())), 32)
            self.assertTrue(image.tobytes() not in results.values(), label)
            results[label] = image.tobytes()
