import json
import os
from pathlib import Path
import tempfile
import unittest


class BvhMeshTests(unittest.TestCase):
    def test_exports(self):
        import trimesh
        from ssui_3dmodel.bvhmesh_worker import export, topology
        mesh = trimesh.creation.box(extents=[1, 2, 3])
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            export(mesh, root, {})
            report = json.loads((root / 'report.json').read_text())['topology']
            self.assertTrue(report['watertight'])
            for ext in ('glb', 'obj'):
                loaded = trimesh.load(root / ('mesh.' + ext), force='mesh')
                self.assertEqual(topology(loaded), report)
                self.assertEqual(list(loaded.extents), [1, 3, 2])
        mesh.update_faces(list(range(11)))
        self.assertEqual(topology(mesh)['boundary_edges'], 3)
        mesh.faces = list(mesh.faces) + [mesh.faces[0]]
        self.assertEqual(topology(mesh)['duplicate_faces'], 1)
        self.assertGreater(topology(mesh)['nonmanifold_edges'], 0)
        mesh.vertices[0, 0] = float('nan')
        with self.assertRaises(ValueError):
            topology(mesh)

    def test_varlen(self):
        import torch
        from ssui_3dmodel import bvhmesh_worker as worker
        q = torch.randn(5, 2, 4)
        kv = torch.randn(6, 2, 2, 4)
        qs, ks = torch.tensor([0, 2, 5]), torch.tensor([0, 4, 6])

        def ref(q, k, v):
            scores = torch.einsum('ihd,jhd->hij', q, k) / 2
            return torch.einsum('hij,jhd->ihd', scores.softmax(-1), v)

        expected = torch.cat([ref(q[:2], *kv[:4].unbind(1)), ref(q[2:], *kv[4:].unbind(1))])
        torch.testing.assert_close(worker.flash_attn_varlen_kvpacked_func(q, kv, qs, ks, 3, 4), expected)
        packed = torch.stack([q, q, q], dim=1)
        expected = torch.cat([ref(*part.unbind(1)) for part in packed.split([2, 3])])
        torch.testing.assert_close(worker.flash_attn_varlen_qkvpacked_func(packed, qs, 3), expected)

    def test_invalid_steps(self):
        from ssui_3dmodel.BvhMesh import BvhMeshModel
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / 'trellis2/pipelines'
            source.mkdir(parents=True)
            (source / 'trellis2_image_to_octmesh.py').touch()
            with self.assertRaises(ValueError):
                BvhMeshModel.load(tmp, tmp).generate(None, tmp, steps=0)

    def test_pack(self):
        import torch
        from scripts.bvhmesh_pack import pack
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            flows = root / 'checkpoints/image_to_mesh'
            flows.mkdir(parents=True)
            state = {'blocks.0.linear.weight': torch.ones(3, 2), 'other': torch.ones(1)}
            for stage in ('ss', 'slat'):
                torch.save(state, flows / f'{stage}_flow.pt')
            pack(root)
            for stage in ('ss', 'slat'):
                packed = torch.load(flows / f'{stage}_flow.bf16.pt', weights_only=True)
                self.assertEqual(packed['blocks.0.linear.weight'].dtype, torch.bfloat16)
                self.assertEqual(packed['other'].dtype, torch.float32)

    def test_workflow(self):
        from unittest.mock import patch
        from ss_executor.__main__ import Executor, Task
        script = Path(__file__).resolve().parents[1] / 'examples/advance/workflow-bvhmesh.py'
        executor = Executor()
        args = dict(script=str(script), callable='img2mesh_bvhmesh')
        controls = executor._execute_task(Task(**args, is_prepare=True))['Generate BvhMesh']
        self.assertEqual(controls['steps']['default'], 25)
        self.assertEqual(controls['seed']['default'], 42)
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {
                'SSUI_BVHMESH_SOURCE': tmp, 'SSUI_BVHMESH_MODELS': tmp}):
            from PIL import Image
            image = Path(tmp) / 'input.png'
            Image.new('RGB', (4, 4)).save(image)
            params = {'image': {'function': 'ssui.base.Image.load', 'params': {'path': str(image)}}}
            with self.assertRaisesRegex(FileNotFoundError, 'Missing BvhMesh checkout'):
                executor._execute_task(Task(**args, params=params))
            pipeline = Path(tmp) / 'trellis2/pipelines/trellis2_image_to_octmesh.py'
            pipeline.parent.mkdir(parents=True)
            pipeline.touch()
            with self.assertRaisesRegex(FileNotFoundError, 'ss_flow.pt'):
                executor._execute_task(Task(**args, params=params))

    @unittest.skipUnless(os.environ.get('SSUI_BVHMESH_REAL') == '1', 'opt-in GPU inference')
    def test_real_workflow(self):
        import trimesh
        import numpy as np
        from ss_executor.__main__ import Executor, Task
        from ssui_3dmodel.BvhMesh import BvhMeshModel
        root = Path(__file__).resolve().parents[1]
        script = root / 'examples/advance/workflow-bvhmesh.py'
        image = BvhMeshModel.local().source / 'assets/examples/images/chair.png'
        executor = Executor()
        args = dict(script=str(script), callable='img2mesh_bvhmesh')
        executor._execute_task(Task(**args, is_prepare=True))
        params = {'image': {'function': 'ssui_3dmodel.Pixal3D.LoadPixal3DImage', 'params': {'path': str(image)}}}
        result, = executor._execute_task(Task(**args, params=params,
            details={'Generate BvhMesh': {'seed': 42, 'steps': 25}}))
        self.assertEqual(result['type'], 'mesh')
        self.assertTrue(json.loads(Path(result['preview_path']).read_text()))
        report = result['quality']
        if report['hip']:
            self.assertGreater(report['sparse_sdpa_calls'], 0)
            self.assertEqual(report['ocnn_disable_triton'], '1')
        mesh = trimesh.load(result['path'], force='mesh', process=False)
        self.assertTrue(np.isfinite(mesh.vertices).all())
        self.assertGreater(len(mesh.faces), 0)
        self.assertEqual(len(mesh.faces), report['topology']['faces'])
        print(json.dumps(result, indent=2))
        if os.getenv('SSUI_BVHMESH_REFERENCE'):
            ref = trimesh.load(os.environ['SSUI_BVHMESH_REFERENCE'], force='mesh', process=False)
            np.testing.assert_array_equal(mesh.faces, ref.faces)
            np.testing.assert_allclose(mesh.vertices, ref.vertices, atol=1e-5)

    def test_ui_artifacts(self):
        from unittest.mock import patch
        from types import SimpleNamespace
        import trimesh
        from PIL import Image
        from ss_executor.__main__ import convert_task_return
        from ssui_3dmodel.BvhMesh import BvhMeshModel
        from ssui_3dmodel.bvhmesh_worker import export
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'ssproject.yaml').touch()
            pipeline = root / 'trellis2/pipelines/trellis2_image_to_octmesh.py'
            pipeline.parent.mkdir(parents=True)
            pipeline.touch()
            model = BvhMeshModel.load(tmp, tmp)
            with tempfile.TemporaryDirectory() as worker_output:
                export(trimesh.creation.box(), Path(worker_output), {})
                with patch.object(model, 'check_cache'), patch('subprocess.run', return_value=SimpleNamespace(returncode=0)):
                    result = model.generate(Image.new('RGB', (2, 2)), worker_output)
            payload = convert_task_return(result, str(root / 'workflow-bvhmesh.py'))
            self.assertEqual(set(payload['artifacts']), {'OBJ', 'JSON'})
            self.assertEqual(json.loads(Path(payload['artifacts']['JSON']).read_text()), result.quality)
            self.assertEqual(len(trimesh.load(payload['artifacts']['OBJ']).faces), 12)
            self.assertTrue(Path(payload['preview_path']).is_file())
            self.assertTrue(Path(payload['path']).is_file())
