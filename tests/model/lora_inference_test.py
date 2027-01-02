"""Fixed-seed SD1 integration using local weights and a reproducible rank-four adapter."""
import os
from pathlib import Path
import sys
import unittest


@unittest.skipUnless(os.getenv("SSUI_SD1_CHECKPOINT"), "requires a local SD1 checkpoint")
class LoRAInference(unittest.TestCase):
    def test_compare(self):
        import torch
        from safetensors.torch import save_file
        root = Path(__file__).resolve().parents[2]
        sys.path.insert(0, str(root / "extensions/Image"))
        self.addCleanup(sys.path.pop, 0)
        from ssui.base import Prompt
        import runpy
        from ssui_image.SD1 import SD1Model, SD1Lora

        out = root / "build/lora-comparison"
        out.mkdir(parents=True, exist_ok=True)
        adapter = out / "rank4.safetensors"
        generator = torch.Generator().manual_seed(43)
        tensors = {}
        for block, size in enumerate((320, 640, 1280)):
            key = f"lora_unet_down_blocks_{block}_attentions_0_transformer_blocks_0_attn2_to_v"
            tensors[key + ".lora_down.weight"] = torch.randn(4, 768, generator=generator) * .05
            tensors[key + ".lora_up.weight"] = torch.randn(size, 4, generator=generator) * .05
        save_file(tensors, str(adapter))
        workflow = runpy.run_path(str(root / "desktop/src-tauri/workflow/image-generation/workflow-sd1.py"))
        cfg = workflow["config"]
        cfg.set_prepared(False)
        cfg("Denoise")["seed"] = 1234
        cfg("Denoise")["steps"] = 12
        base = SD1Model.load(os.environ["SSUI_SD1_CHECKPOINT"])
        items = [SD1Lora.load_one(str(adapter), w) for w in (1, -.25)]
        prompts = Prompt("a lighthouse on a rocky cliff at sunset, oil painting"), Prompt("blur")
        original, adapted = workflow["txt2imgWithLora"](base, items, *prompts)
        restored = workflow["txt2img"](base, *prompts)
        for name, image in (("base", original), ("stack", adapted), ("restored", restored)):
            image._image.save(out / (name + ".png"))
        self.assertTrue(original._image.tobytes() != adapted._image.tobytes())
        self.assertTrue(original._image.tobytes() == restored._image.tobytes())
