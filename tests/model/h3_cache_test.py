"""Small CPU regression for the Ref2VA inference cache."""
import sys
import unittest
from pathlib import Path
from unittest.mock import patch


class TestH3Cache(unittest.TestCase):
    def test_projection_and_restore(self):
        import torch
        from torch import nn

        runtime = Path(__file__).resolve().parents[2] / "extensions/Video/codecopsd_runtime"
        with patch.object(sys, "path", [str(runtime), *sys.path]):
            from codecopsd import mapped
            from codecopsd.h3.transformer_minimax_h3 import MiniMaxH3AdaLayerNormModulation

        class Block(nn.Module):
            def __init__(self):
                super().__init__()
                self.adaln_proj = MiniMaxH3AdaLayerNormModulation(4, 2)
                self.fc = nn.Linear(2, 2)

            def forward(self, x):
                return self.fc(self.adaln_proj(x)[0])

        model = nn.Module()
        block = Block()
        model.transformer_blocks = nn.ModuleList([block])
        inputs = [torch.randn(n, 4) for n in (2, 3)]
        original = [p.data_ptr() for p in block.parameters()]
        with torch.no_grad(), patch.object(mapped, "_free_vram", return_value=0):
            expected = [block(x) for x in inputs]
            mapped.stream_layers(model, model.transformer_blocks, "cpu")
            with self.assertRaisesRegex(RuntimeError, "cancelled"):
                with mapped.denoise_cache(model, inputs, "cpu") as state:
                    for step, x in enumerate(inputs):
                        state["step"] = step
                        self.assertTrue(torch.equal(block(x), expected[step]))
                    raise RuntimeError("cancelled")
            self.assertEqual(original, [p.data_ptr() for p in block.parameters()])
            self.assertFalse(hasattr(block.adaln_proj, "_h3_table"))
            self.assertTrue(torch.equal(block(inputs[0]), expected[0]))
