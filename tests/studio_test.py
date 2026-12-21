import os
import unittest
from server.studio import Job, Guide, decode_image


class StudioTest(unittest.TestCase):
    def test_invalid(self):
        for extra in (dict(name="../oops"), dict(steps=0), dict(rank=-1), dict(base="model.pkl"),
                      dict(width=513), dict(loras=[dict(path="x.pt", weight=1)])):
            with self.assertRaises(ValueError):
                Job(**(dict(base="a.safetensors") | extra))
        with self.assertRaises(ValueError):
            Guide(kind="ControlNet", path="x", image="x", begin=.9, end=.1)
        with self.assertRaises(ValueError):
            decode_image("data:image/png;base64,eA==")

    def test_resume_key_is_a_local_job_not_a_path(self):
        for job in ("../elsewhere", "a" * 31, "Z" * 32):
            with self.assertRaises(ValueError):
                Job(mode="train", base="a.safetensors", trigger="x", images=[dict(image="data")],
                    resume={"job": job, "step": 3})
        with self.assertRaises(ValueError):
            Job(mode="train", base="a.safetensors", trigger="x", steps=3, images=[dict(image="data")],
                resume={"job": "a" * 32, "step": 3})

    def test_training_requires_images(self):
        with self.assertRaises(ValueError):
            Job(base="x.safetensors", mode="train", trigger="abc", images=[])

    def test_stack(self):
        job = Job(base="x.safetensors", guides=[dict(kind="IP", path="a.safetensors",
                  encoder="local", image="x", weight=w) for w in (.2, .7)])
        self.assertEqual([g.weight for g in job.guides], [.2, .7])

    def test_finished_worker_is_reaped_before_next_submission(self):
        from unittest.mock import Mock, patch
        import subprocess
        from server import studio
        previous = Mock()
        previous.poll.return_value = None
        with patch.object(studio, "_active", previous), patch.object(studio, "_key", "a"*32):
            self.assertTrue(studio.occupied("b"*32))
            previous.wait.side_effect = subprocess.TimeoutExpired("worker", 1)
            self.assertTrue(studio.occupied("a"*32, finished=True))
            previous.wait.side_effect = None
            self.assertFalse(studio.occupied("a"*32, finished=True))

    def test_restart_matches_uninterrupted_adam(self):
        import tempfile
        from pathlib import Path
        import torch
        from backend.lora_training import train_layers
        from backend.training_checkpoint import Checkpoint

        net = torch.nn.Module()
        net.attn2 = torch.nn.Module()
        net.attn2.to_k = torch.nn.Linear(4, 3)
        rng = torch.Generator()
        def run(n, checkpoint=None):
            rng.manual_seed(7)
            def loss(step):
                return net.attn2.to_k(torch.randn(2, 4, generator=rng)).square().mean()
            return train_layers(net, loss, steps=n, rank=2, lr=.001, seed=7,
                                checkpoint=checkpoint, generator=rng)

        expected, losses = run(6)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "resume.safetensors"
            run(3, Checkpoint(path, "data", 3))
            actual, history = run(6, Checkpoint(path, "data", 0, source=path))
            self.assertEqual(losses, history)
            for k in expected:
                self.assertTrue(torch.equal(expected[k], actual[k]))
            with self.assertRaises(ValueError):
                run(6, Checkpoint(path, "changed", 0, source=path))

    @unittest.skipUnless(os.getenv("STUDIO_COMPARE"), "requires paired GUI runs")
    def test_real_resume(self):
        import json
        from pathlib import Path
        import torch
        from safetensors.torch import load_file

        root = Path(os.environ["SSUI_MODEL_DIR"])
        prefix = os.environ["STUDIO_COMPARE"]
        def run(label):
            path = root / "lora" / f"{prefix}-{label}.safetensors"
            result = load_file(path)
            for file in (root / ".studio").glob("*/state.json"):
                state = json.loads(file.read_text(encoding="utf8"))
                if state.get("path") == str(path.resolve()):
                    return result, state
            self.fail(f"No job result for {path}")

        a, base = run("baseline")
        b, restored = run("restart")
        self.assertEqual(base["losses"], restored["losses"])
        self.assertEqual(len(base["losses"]), 6)
        self.assertEqual(base["resumeSteps"], [3])
        self.assertEqual(restored["resumeSteps"], [])
        self.assertTrue(a)
        self.assertEqual(a.keys(), b.keys())
        for key in a:
            self.assertTrue(torch.equal(a[key], b[key]), key)
        print("Matched optimizer trajectory and", len(a), "tensors across app restart")
