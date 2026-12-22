"""Provider and lazy-normalizer contracts without models or FST compilation."""
import ast
from pathlib import Path
import types
import unittest
from unittest.mock import Mock, patch

import torch


class TestCosyVoiceFrontend(unittest.TestCase):
    def frontend(self, *, hip=None, gpu=True, providers=("CUDAExecutionProvider",)):
        path = Path(__file__).resolve().parents[1] / "extensions/Voice/vendor/cosyvoice/cli/frontend.py"
        tree = ast.parse(path.read_text())
        cls = next(node for node in tree.body if isinstance(node, ast.ClassDef))
        self.ort = Mock()
        self.ort.get_available_providers.return_value = list(providers)
        self.zh, self.en = Mock(), Mock()
        namespace = dict(Callable=object, torch=torch, onnxruntime=self.ort,
                         os=__import__("os"), use_ttsfrd=False, ZhNormalizer=self.zh,
                         EnNormalizer=self.en, logging=Mock(), Generator=types.GeneratorType)
        exec(compile(ast.Module(body=[cls], type_ignores=[]), str(path), "exec"), namespace)
        with patch.object(torch.cuda, "is_available", return_value=gpu), \
             patch.object(torch.version, "hip", hip), patch.dict("os.environ", {"SSUI_COSYVOICE_TN_CACHE": "/tmp/ssui-tn-fixture"}):
            result = namespace["CosyVoiceFrontEnd"](Mock(), Mock(), "camp.onnx", "tokens.onnx")
        return result

    def test_nvidia_preloads_and_activates_cuda(self):
        self.frontend()
        self.ort.preload_dlls.assert_called_once_with()
        self.assertEqual(self.ort.InferenceSession.call_args.kwargs["providers"],
                         ["CUDAExecutionProvider", "CPUExecutionProvider"])

    def test_rocm_uses_cpu_tokenizer_without_nvidia_preload(self):
        self.frontend(hip="6.4")
        self.ort.preload_dlls.assert_not_called()
        self.assertEqual(self.ort.InferenceSession.call_args.kwargs["providers"], ["CPUExecutionProvider"])

    def test_missing_cuda_provider_retains_cpu_fallback(self):
        self.frontend(providers=())
        self.assertEqual(self.ort.InferenceSession.call_args.kwargs["providers"], ["CPUExecutionProvider"])

    def test_normalization_bypass_does_not_build_fsts(self):
        frontend = self.frontend(gpu=False)
        self.assertEqual(frontend.tn_cache_dir, "/tmp/ssui-tn-fixture")
        self.assertEqual(frontend.text_normalize("Hello", text_frontend=False), ["Hello"])
        self.zh.assert_not_called()
        self.en.assert_not_called()
