import unittest
import torch


class WanTrainingTests(unittest.TestCase):
    def test_training_only(self):
        from server.studio import Job
        opts = dict(family="Wan21", base="diffusion_pytorch_model.safetensors",
                    trigger="spin", images=[dict(image="spin.mp4")])
        with self.assertRaises(ValueError):
            Job(**opts)
        Job(**opts, mode="train")
        with self.assertRaises(ValueError):
            Job(**opts, mode="train", frames=6)

    def test_roundtrip(self):
        from backend.lora_training import train_layers
        from backend.lora import apply_dit_lora
        from safetensors.torch import save_file
        import tempfile
        from pathlib import Path
        net = torch.nn.Module()
        net.self_attn = torch.nn.Module()
        net.self_attn.q = torch.nn.Linear(4, 4)
        x = torch.ones(2, 4)
        original = net.self_attn.q(x).detach()
        weights, losses = train_layers(net, lambda _: net.self_attn.q(x).square().mean(),
                                       steps=2, rank=2, lr=.01, seed=4, wan=True)
        self.assertEqual(len(losses), 2)
        torch.testing.assert_close(net.self_attn.q(x), original)
        with tempfile.TemporaryDirectory() as directory:
            path = str(Path(directory) / "spin.safetensors")
            save_file(weights, path)
            apply_dit_lora(net, path)
        self.assertFalse(torch.equal(net.self_attn.q(x), original))

    def test_video_sampling(self):
        import cv2
        import tempfile
        import numpy as np
        from pathlib import Path
        from backend.wan_training import clip_tensor
        with tempfile.TemporaryDirectory() as tmp:
            path = str(Path(tmp) / "move.avi")
            writer = cv2.VideoWriter(path, cv2.VideoWriter_fourcc(*"MJPG"), 16, (64, 32))
            try:
                for i in range(5):
                    frame = np.zeros((32, 64, 3), np.uint8)
                    frame[:, 16:48, 2] = 50 * i
                    writer.write(frame)
            finally:
                writer.release()
            clip = clip_tensor(path, 5, 32)
            shifted = clip_tensor(path, 3, 32, start=2)
            torch.testing.assert_close(shifted, clip[:, :, 2:])
            from unittest.mock import patch
            with patch.object(cv2, "VideoCapture") as capture:
                capture.return_value.isOpened.return_value = False
                fallback = clip_tensor(path, 5, 32)
                torch.testing.assert_close(clip_tensor(path, 3, 32, start=2), fallback[:, :, 2:])
                self.assertTrue((fallback[0, 0].mean((1, 2)).diff() > 0).all())
                with self.assertRaises(ValueError):
                    clip_tensor(path, 9, 32)
            self.assertEqual(tuple(clip.shape), (1, 3, 5, 32, 32))
            self.assertTrue((clip[0, 0].mean((1, 2)).diff() > 0).all())
            with self.assertRaises(ValueError):
                clip_tensor(path, 9, 32)

    def test_wan22_config(self):
        from server.studio import Job
        opts = dict(family="Wan22_5B", mode="train", trigger="spin",
                    base="diffusion_pytorch_model-00001-of-00003.safetensors",
                    images=[dict(image="spin.mp4", start_frame=12)])
        self.assertEqual(Job(**opts).images[0].start_frame, 12)
        with self.assertRaises(ValueError):
            Job(**dict(opts, mode="generate"))
        with self.assertRaises(ValueError):
            Job(**dict(opts, images=[dict(image="a.mp4", start_frame=-1)]))

    def test_incomplete_shards(self):
        from backend.wan_training import wan_shards
        from pathlib import Path
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as tmp:
            files = [Path(tmp) / f"diffusion_pytorch_model-{n:05d}-of-00002.safetensors" for n in (1, 2)]
            files[0].touch()
            with self.assertRaises(ValueError):
                wan_shards(files[0])
            files[1].touch()
            self.assertEqual(wan_shards(files[1]), files)
