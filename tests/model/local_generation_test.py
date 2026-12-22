"""Opt-in pretrained checks. Select one method at a time on unified-memory GPUs."""
import json
import os
from pathlib import Path
import time
import unittest

from tests.utils import model_output_dir, should_run_model_tests


@unittest.skipUnless(should_run_model_tests(), "requires pretrained video weights")
class LocalGenerationTest(unittest.TestCase):
    def _generate(self, name, generate, fps):
        import imageio.v2 as imageio
        import numpy as np
        import torch
        from ssui.base import Prompt
        from ssui.config import SSUIConfig

        config = SSUIConfig()("Generate Video")
        count = int(os.getenv("SSUI_VIDEO_TEST_FRAMES", "25"))
        steps = int(os.getenv("SSUI_VIDEO_TEST_STEPS", "20"))
        config["num_frames"] = count
        config["num_inference_steps"] = steps
        config["seed"] = 42
        prompt = ("A bright red toy car rolls slowly from left to right across a wooden table. "
                  "Close-up, fixed camera, warm sunlight from a window, softly blurred background.")
        cuda = torch.cuda.is_available()
        if cuda:
            torch.cuda.reset_peak_memory_stats()
        start = time.perf_counter()
        frames = generate(config, Prompt(prompt), Prompt("blurry, distorted, text, watermark"))
        if cuda:
            torch.cuda.synchronize()
        elapsed = time.perf_counter() - start
        self.assertEqual(len(frames), count)
        with model_output_dir(name) as output:
            dest = Path(output)
            path = dest / "video.mp4"
            with imageio.get_writer(str(path), fps=fps, macro_block_size=1) as writer:
                for frame in frames:
                    writer.append_data(np.asarray(frame._image.convert("RGB")))
            with imageio.get_reader(str(path)) as reader:
                decoded = np.stack([frame for frame in reader])
            self.assertEqual(len(decoded), count)
            self.assertEqual(decoded.shape[1:3], frames[0]._image.size[::-1])
            motion = float(np.abs(np.diff(decoded.astype(np.int16), axis=0)).mean())
            report = dict(prompt=prompt, seed=42, steps=steps, fps=fps, frames=count,
                          size=frames[0]._image.size, elapsed_seconds=elapsed,
                          mean_frame_delta=motion, device=torch.cuda.get_device_name() if cuda else "cpu",
                          peak_cuda_allocated_gib=torch.cuda.max_memory_allocated() / 2**30 if cuda else None)
            (dest / "result.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
            print(report, flush=True)
            self.assertGreater(float(decoded.std()), 1)
            self.assertGreater(motion, 0)

    def test_hunyuan15(self):
        from ssui_video.Hunyuan15 import Hunyuan15Generate
        self._generate("hunyuan15", Hunyuan15Generate, 24)

    def test_longcat(self):
        from ssui_video.LongCat import LongCatGenerate
        self._generate("longcat", LongCatGenerate, 15)
