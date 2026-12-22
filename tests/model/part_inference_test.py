"""Real P3-SAM and HoloPart via the public SSUI nodes."""
import json
import os
from pathlib import Path
import unittest

from tests.utils import should_run_model_tests


@unittest.skipUnless(should_run_model_tests() and os.environ.get("SSUI_SEGMENT_SAMPLE"),
                     "Requires P3-SAM, HoloPart and a local input mesh")
class PartInference(unittest.TestCase):
    def test_complete(self):
        import trimesh
        from ssui import Mesh
        from ssui_3dmodel.Retopology import segment_parts
        from ssui_3dmodel.HoloPart import complete_parts
        source = trimesh.load(os.environ["SSUI_SEGMENT_SAMPLE"], force="mesh")
        parts = segment_parts(Mesh(source))
        print(parts.artifacts, flush=True)
        result = complete_parts(parts, steps=6, resolution=7)
        print(result.artifacts, flush=True)
        report = json.loads(Path(result.artifacts["completion.json"]).read_text(encoding="utf-8"))
        self.assertGreater(report["input_parts"], 1)
        self.assertEqual(len(result._model.geometry), report["input_parts"])
        self.assertTrue(all(part["nonmanifold_edges"] == 0 for part in report["preparation"]["parts"]))
