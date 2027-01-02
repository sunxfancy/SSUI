import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import torch


class DualTests(unittest.TestCase):
    def test_settings(self):
        from server.studio import Job
        data = dict(family="Wan22_A14B", mode="train", base="high.safetensors",
                    low_base="low.safetensors", trigger="spin", images=[dict(image="move.mp4")],
                    high=dict(steps=2, rank=1, lr=.002), low=dict(steps=3, rank=2, lr=.001))
        self.assertEqual(Job(**data).steps, 5)
        for patch in [dict(low_base=data["base"]), dict(low=dict(steps=0)), dict(mode="generate")]:
            with self.assertRaises(ValueError):
                Job(**{**data, **patch})

    def test_pair(self):
        from backend.lora import apply_wan_pair
        from safetensors.torch import save_file
        with TemporaryDirectory() as tmp:
            path = str(Path(tmp) / "pair.safetensors")
            modules = [torch.nn.Sequential(torch.nn.Linear(2, 2, bias=False)) for _ in range(2)]
            weights = {}
            for name, rank in [("high", 1), ("low", 2)]:
                weights[name+".0.lora_A.weight"] = torch.ones(rank, 2)
                weights[name+".0.lora_B.weight"] = torch.ones(2, rank)
            for m in modules:
                m[0].weight.data.zero_()
            save_file(weights, path, metadata={"ssui_pair":"wan22.t2v.v1"})
            from server.adapter_info import available_adapters
            from unittest.mock import patch
            import os
            with patch.dict(os.environ, SSUI_MODEL_DIR=tmp):
                library = Path(tmp) / "lora"
                library.mkdir()
                for task in ("t2v", "i2v"):
                    save_file(weights, str(library / (task + ".safetensors")),
                              metadata={"ssui_pair":f"wan22.{task}.v1", "ss_base_model_version":"Wan2.2-A14B-" + task})
                self.assertEqual({m.name for m in available_adapters([])}, {"t2v", "i2v"})
            with self.assertRaises(ValueError):
                apply_wan_pair(*modules, path, .5, "", 1., "i2v")
            apply_wan_pair(*modules, path, .5, "", 1., "t2v")
            for i, m in enumerate(modules):
                torch.testing.assert_close(m[0].weight, torch.full((2, 2), (i+1)*.5))

    def test_each_restart(self):
        self.run_restarts("t2v")
        self.run_restarts("i2v")

    def run_restarts(self, task):
        import json
        from tests.wan_dual_fixture import setup, worker
        from safetensors.torch import load_file
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            job = setup(root)
            job['task'] = task
            for i in (0, 1, 2, 3, 4):
                folder = root / ".studio" / str(i).zfill(32)
                folder.mkdir(parents=True)
                if i:
                    job["resume"] = dict(job="0"*32, step=i)
                (folder / "job.json").write_text(json.dumps(job))
                worker(folder)
                state = json.loads((folder / "state.json").read_text())
                self.assertEqual(state["phase"], "done", state)
                result = load_file(state["path"])
                if i == 0:
                    original = result
                    self.assertEqual(state["resumeSteps"], [1,2,3,4])
                else:
                    self.assertEqual(result.keys(), original.keys())
                    for k in original:
                        torch.testing.assert_close(result[k], original[k], rtol=0, atol=0)
