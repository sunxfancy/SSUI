"""SSUI adapter for BvhMesh. Keep upstream imports in a separate interpreter."""
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from ssui.annotation import param
from ssui.base import Image, Mesh
from ssui.config import SSUIConfig
from ssui.controller import Random, Slider


class BvhMeshModel:
    def __init__(self, source, models):
        self.source = Path(source).resolve()
        self.models = Path(models).resolve()

    @staticmethod
    def load(source: str = "BvhMesh", models: str = "models/BvhMesh") -> "BvhMeshModel":
        return BvhMeshModel(source, models)

    @staticmethod
    def local():
        root = Path(__file__).resolve().parents[3]
        return BvhMeshModel(os.environ.get('SSUI_BVHMESH_SOURCE', root / 'BvhMesh'),
                            os.environ.get('SSUI_BVHMESH_MODELS', root / 'models/BvhMesh'))

    def check_cache(self):
        required = ('checkpoints/image_to_mesh/ss_flow.pt', 'checkpoints/image_to_mesh/slat_flow.pt',
                    'checkpoints/ss_vae/ss_vae_decoder.pt', 'checkpoints/octbvh_vae/octbvh_vae.pth',
                    'checkpoints/edgematch/edgematch.pth', 'dino/config.json', 'dino/model.safetensors')
        for name in required:
            path = self.models / name
            if not path.is_file() or not path.stat().st_size:
                raise FileNotFoundError(f'Missing or empty BvhMesh file: {path}. See doc/BvhMesh.md')
            if name.endswith('_flow.pt'):
                packed = path.with_suffix('.bf16.pt')
                if packed.exists() and (not packed.stat().st_size or packed.stat().st_mtime < path.stat().st_mtime):
                    raise ValueError(f'Stale or empty {packed}. Run scripts/bvhmesh_pack.py again.')

    def generate(self, image, output, seed=42, steps=25):
        import trimesh
        if not (self.source / 'trellis2/pipelines/trellis2_image_to_octmesh.py').is_file():
            raise FileNotFoundError(f'Missing BvhMesh checkout at {self.source}')
        if not 1 <= steps <= 100:
            raise ValueError("steps must be between 1 and 100")
        self.check_cache()
        output = Path(output).resolve()
        env = os.environ.copy()
        deps = self.models / 'deps'
        if deps.is_dir():
            env['PYTHONPATH'] = str(deps) + os.pathsep + env.get('PYTHONPATH', '')
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / 'input.png'
            image.save(path)
            run = subprocess.run([sys.executable, str(Path(__file__).with_name('bvhmesh_worker.py')),
                            str(self.source), str(self.models), str(path), str(output),
                            '--seed', str(seed), '--steps', str(steps)], env=env, cwd=tmp, stderr=subprocess.PIPE)
            if run.returncode:
                reason = run.stderr.decode(errors="replace").strip()[-2000:]
                raise RuntimeError(f"BvhMesh worker exited {run.returncode}: {reason}")
        result = Mesh(trimesh.load(output / 'mesh.glb', force='mesh', process=False))
        result.export_obj = True
        result.quality = json.loads((output / 'report.json').read_text(encoding='utf8'))
        return result


@param('seed', Random(), default=42)
@param('steps', Slider(1, 100, 1), default=25)
def BvhMeshImageToMesh(config: SSUIConfig, model: BvhMeshModel, image: Image) -> Mesh:
    if config.is_prepare():
        return Mesh()
    if image is None or image._image is None:
        raise ValueError("An input image is required")
    with TemporaryDirectory() as output:
        return model.generate(image._image, output, int(config['seed']), int(config['steps']))
