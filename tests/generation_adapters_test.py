"""Check SSUI-to-model argument boundaries without installing GPU kernels."""
import importlib.util
from pathlib import Path
import sys
import types
import unittest
from tests.utils import load_isolated_adapter
from unittest.mock import Mock, patch


class WrappedImage:
    def __init__(self, image=None):
        self._image = image


class WrappedMesh:
    def __init__(self, model=None):
        self._model = model


class Config(dict):
    def is_prepare(self):
        return False


def load_adapter(relative_path, extra):
    # Initialize the real shared runtime before replacing individual SDK modules.
    import ssui.model_memory
    exports = {
        'torch': dict(nn=types.SimpleNamespace(Module=object), bfloat16=object()),
        'ssui.annotation': dict(param=lambda *a, **kw: lambda fn: fn),
        'backend.contracts.media': dict(Image=WrappedImage, Mesh=WrappedMesh, Prompt=object),
        'ssui.config': dict(SSUIConfig=Config),
        'ssui.controller': dict(Random=Mock(), Slider=Mock(), Switch=Mock(), Select=Mock()),
        'backend.quantization.workflow': dict(int8_quantizer=Mock(), fp8_storage_dtype=Mock(), load_dit_with_storage_dtype=Mock()),
        'backend.plugins.video._runtime': dict(wan_runtime=lambda: {'device': 'cuda', 'torch_dtype': object()}),
        **extra,
    }
    modules = {}
    for name, attrs in exports.items():
        modules[name] = types.ModuleType(name)
        modules[name].__dict__.update(attrs)
    path = Path(__file__).resolve().parents[1] / relative_path
    spec = importlib.util.spec_from_file_location('ssui_video._adapter_under_test' if 'Video/' in relative_path else '_generation_adapter_under_test', path)
    module = importlib.util.module_from_spec(spec)
    with patch.dict(sys.modules, modules):
        load_isolated_adapter(spec, module)
    return module


class GenerationAdaptersTest(unittest.TestCase):
    def test_wan_keeps_frame_count_separate_from_sampling_steps(self):
        pipeline = Mock(return_value=['frame'])
        factory = Mock()
        factory.from_model_manager.return_value = pipeline
        module = load_adapter('extensions/Video/ssui_video/Wan.py', {
            'diffsynth': dict(ModelManager=object, WanVideoPipeline=factory),
            'modelscope': dict(snapshot_download=Mock()),
        })
        config = Config(num_frames=17, num_inference_steps=2, seed=42, tiled=True)
        prompt = types.SimpleNamespace(text='a walking robot')
        image = WrappedImage(object())
        result = module.WanImageTextToVideo(
            config, types.SimpleNamespace(model_manager=object()), image, prompt, prompt)
        args = pipeline.call_args.kwargs
        self.assertEqual(args['num_frames'], 17)
        self.assertEqual(args['num_inference_steps'], 2)
        self.assertIs(args['input_image'], image._image)
        self.assertEqual(result[0]._image, 'frame')

    def test_trellis_unwraps_image_before_preprocessing(self):
        exporter = Mock(return_value='mesh')
        module = load_adapter('extensions/3D-Model/ssui_3dmodel/Trellis.py', {})
        pipeline = Mock()
        pipeline.run.return_value = {'gaussian': ['g'], 'mesh': ['m']}
        image = WrappedImage(object())
        config = Config(seed=7, preprocess_image=True, sparse_structure_steps=2,
                        sparse_structure_cfg=7.5, slat_steps=2, slat_cfg=3, export_mode='gaussian_texture')
        # GenModel imports the exporter lazily, after load_adapter has restored sys.modules.
        utils = types.ModuleType('trellis.utils')
        utils.postprocessing_utils = types.SimpleNamespace(to_glb=exporter)
        with patch.dict(sys.modules, {'trellis.utils': utils}):
            result = module.GenModel(config, types.SimpleNamespace(getModel=lambda: pipeline, model=pipeline), image)
        exporter.assert_called_once_with('g', 'm', simplify=0.95, texture_size=1024)
        self.assertIs(pipeline.run.call_args.kwargs['image'], image._image)
        self.assertEqual(result._model, 'mesh')
