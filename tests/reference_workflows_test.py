"""Real CPU reference workflows, including sandbox discovery and encoded artifacts."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import imageio.v2 as iio
import trimesh
from PIL import Image as Pixels
from ss_executor.loader import SSLoader
from ss_executor.results import serialize_result
from ssui import Image, Mesh, Video


class ReferenceWorkflowsTest(unittest.TestCase):
    def setUp(self):
        workspace = TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.root = Path(workspace.name)
        self.source = self.root / "input.png"
        Pixels.new("RGB", (3, 2), "#123456").save(self.source)

    def render(self, kind, expected):
        project = Path(__file__).resolve().parents[1] / "examples" / "reference"
        loader = SSLoader()
        loader.load(str(project / f"workflow-{kind}.py"))
        loader.Execute()
        self.assertEqual(loader.GetConfig("generate"), {})
        [(generate, inputs, output)] = loader.callables
        self.assertEqual(inputs, {"image": Image})
        self.assertIs(output, expected)
        result = generate(image=Image.load(str(self.source)))
        self.assertIsInstance(result, expected)
        return serialize_result(result, self.root)["path"]

    def test_image(self):
        with Pixels.open(self.render("image", Image)) as image:
            self.assertEqual(image.size, (3, 2))
            self.assertEqual(image.getpixel((1, 0)), (237, 203, 169))

    def test_video(self):
        with iio.get_reader(self.render("video", Video), format="ffmpeg") as reader:
            self.assertEqual(reader.get_meta_data()["fps"], 12)
            frames = [frame for frame in reader]
        self.assertEqual(len(frames), 24)
        self.assertEqual(frames[0].shape, (144, 256, 3))
        self.assertGreater(frames[0][21, 18].mean(), 200)
        self.assertLess(frames[12][21, 18].mean(), 100)

    def test_mesh(self):
        model = trimesh.load(self.render("3d", Mesh), force="mesh")
        self.assertTrue(model.is_watertight)
        self.assertEqual(len(model.faces), 12)
        self.assertEqual(model.visual.face_colors[0].tolist(), [18, 52, 86, 255])
