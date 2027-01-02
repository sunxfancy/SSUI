import inspect
import os
from pathlib import Path
import runpy
import unittest
from unittest.mock import Mock, patch

from PIL import Image as PILImage
import torch

from ssui.base import Image, Prompt, Video
from ssui.config import SSUIConfig
from ssui_video import Hunyuan15, LongCat


class VideoGenerationTest(unittest.TestCase):
    def setUp(self):
        self.config = SSUIConfig()("generate")
        self.args = (self.config, Prompt("ocean"), Prompt("fog"))
        self.frame = PILImage.new("RGB", (64, 64))

    def test_hunyuan_modes(self):
        with patch.object(Hunyuan15, "_load") as load:
            pipe = load.return_value
            pipe.return_value.frames = [[self.frame]]
            for mode, image in (("t2v", None), ("i2v", Image(self.frame))):
                frames = Hunyuan15.Hunyuan15Generate(*self.args, image=image)
                load.assert_called_with(mode, True)
                self.assertIs(frames[0]._image, self.frame)
                self.assertEqual("image" in pipe.call_args.kwargs, image is not None)
                self.assertEqual(pipe.call_args.kwargs["generator"].initial_seed(), 42)
            pipe.side_effect = RuntimeError("inference failed")
            with self.assertRaisesRegex(RuntimeError, "inference failed"):
                Hunyuan15.Hunyuan15Generate(*self.args)
            self.assertEqual(pipe.maybe_free_model_hooks.call_count, 3)

    def test_longcat_modes_and_cleanup(self):
        pipe = Mock(vram_management_enabled=True, return_value=[self.frame] * 93)
        with patch.object(LongCat, "_load", return_value=pipe):
            for kwargs, count in (({}, 0), ({"image": Image(self.frame)}, 1),
                                  ({"video": Video(frames=[Image(self.frame)] * 20)}, 17)):
                result = LongCat.LongCatGenerate(*self.args, **kwargs)
                refs = pipe.call_args.kwargs["longcat_video"] or []
                self.assertEqual(len(refs), count)
                self.assertTrue(all(ref.size == (832, 480) for ref in refs))
                self.assertEqual(len(result), 76 if count == 17 else 93)
                pipe.load_models_to_device.assert_called_with([])
            pipe.side_effect = RuntimeError("failed")
            with self.assertRaises(RuntimeError):
                LongCat.LongCatGenerate(*self.args)
            self.assertEqual(pipe.load_models_to_device.call_count, 4)

    def test_invalid_inputs_before_loading(self):
        with patch.object(LongCat, "_load") as load, patch.object(Hunyuan15, "_load") as hy:
            with self.assertRaises(ValueError):
                LongCat.LongCatGenerate(*self.args, video=Video())
            self.config["num_frames"] = 8
            for node in (LongCat.LongCatGenerate, Hunyuan15.Hunyuan15Generate):
                with self.assertRaises(ValueError):
                    node(*self.args)
            load.assert_not_called()
            hy.assert_not_called()

    def test_tail_uses_latest_4n_plus_one(self):
        frames = [PILImage.new("RGB", (8, 8), (i, 0, 0)) for i in range(8)]
        self.assertEqual(LongCat._tail(Video(frames=frames), 17), frames[-5:])

    @unittest.skipUnless(os.getenv("SSUI_RUN_VIDEO_RUNTIME_TESTS") == "1", "video dependencies")
    def test_real_workflow_prepare_and_loaders(self):
        from diffusers import HunyuanVideo15Pipeline, HunyuanVideo15ImageToVideoPipeline
        from diffsynth.pipelines.wan_video_new import WanVideoPipeline
        path = Path(__file__).resolve().parents[1] / "examples/advance/workflow-video-local.py"
        with patch("ssui.annotation.callables", []):
            workflows = runpy.run_path(str(path))
        workflows["config"].set_prepared()
        for name in ("txt2vid_hunyuan15", "img2vid_hunyuan15", "txt2vid_longcat",
                     "img2vid_longcat", "extend_longcat"):
            fn = workflows[name]
            args = {"image": Image(), "video": Video(), "prompt": Prompt(""), "negative_prompt": Prompt("")}
            self.assertTrue(fn(**{k: args[k] for k in inspect.signature(fn).parameters}).frames)
        for mode, cls in (("t2v", HunyuanVideo15Pipeline), ("i2v", HunyuanVideo15ImageToVideoPipeline)):
            with patch.object(cls, "from_pretrained") as load:
                Hunyuan15._load(mode, False)
                self.assertEqual(load.call_args.args[0], os.environ.get(
                    f"SSUI_HUNYUAN15_{mode.upper()}",
                    f"hunyuanvideo-community/HunyuanVideo-1.5-Diffusers-480p_{mode}",
                ))
        with patch.object(WanVideoPipeline, "from_pretrained") as load:
            with patch.dict(os.environ, SSUI_LONGCAT_DIT_DIR=""):
                LongCat._load(False)
                self.assertEqual(load.call_args.kwargs["model_configs"][0].model_id, "meituan-longcat/LongCat-Video")
            import tempfile
            with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, SSUI_LONGCAT_DIT_DIR=folder):
                with self.assertRaises(FileNotFoundError):
                    LongCat._load(False)
                shard = Path(folder) / "diffusion_pytorch_model.safetensors"
                shard.touch()
                LongCat._load(False)
                self.assertEqual(load.call_args.kwargs["model_configs"][0].path, [str(shard)])

    @unittest.skipUnless(os.getenv("SSUI_RUN_VIDEO_RUNTIME_TESTS") == "1", "video dependencies")
    def test_small_longcat_forward(self):
        from diffsynth.pipelines.wan_video_new import model_fn_longcat_video, LongCatVideoTransformer3DModel
        dit = LongCatVideoTransformer3DModel(depth=1, hidden_size=128, num_heads=1, caption_channels=32)
        device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        with torch.no_grad(), device:
            dit.to(device)
            x = torch.randn(1, 16, 2, 4, 4)
            y = model_fn_longcat_video(dit, x, torch.tensor([500.]), torch.randn(1, 8, 32),
                                       longcat_latents=torch.zeros_like(x[:, :, :1]))
            self.assertEqual(x.shape, y.shape)
            self.assertTrue(torch.isfinite(y).all())

    @unittest.skipUnless(os.getenv("SSUI_RUN_VIDEO_RUNTIME_TESTS") == "1", "video dependencies")
    def test_small_hunyuan_forward(self):
        from diffusers import HunyuanVideo15Transformer3DModel
        dit = HunyuanVideo15Transformer3DModel(
            num_layers=1, num_refiner_layers=1, num_attention_heads=1,
            text_embed_dim=32, text_embed_2_dim=32, image_embed_dim=32,
        ).eval()
        device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        with torch.no_grad(), device:
            dit.to(device)
            for image in (torch.zeros(1, 4, 32), torch.randn(1, 4, 32)):
                y = dit(
                    hidden_states=torch.randn(1, 65, 2, 4, 4), timestep=torch.tensor([500.]),
                    encoder_hidden_states=torch.randn(1, 8, 32),
                    encoder_hidden_states_2=torch.randn(1, 8, 32),
                    encoder_attention_mask=torch.ones(1, 8, dtype=torch.long),
                    encoder_attention_mask_2=torch.ones(1, 8, dtype=torch.long),
                    image_embeds=image,
                ).sample
                self.assertEqual(y.shape, (1, 32, 2, 4, 4))
                self.assertTrue(torch.isfinite(y).all())

    def test_file_continuation(self):
        import tempfile
        import imageio.v2 as imageio
        import numpy as np
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "test.mp4"
            imageio.mimwrite(str(path), [np.full((32, 32, 3), i * 10, dtype=np.uint8)
                                         for i in range(10)], fps=15)
            tail = LongCat._tail(Video(path=str(path)), 17)
            self.assertEqual(len(tail), 9)
            self.assertGreater(tail[-1].getpixel((0, 0))[0], 80)
