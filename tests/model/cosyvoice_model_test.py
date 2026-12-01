import json
import os
from pathlib import Path
import subprocess
import sys
import unittest
from urllib.request import urlretrieve

from tests.utils import get_test_data_dir, should_run_model_tests, model_output_dir


@unittest.skipUnless(should_run_model_tests(), "需要 SSUI_RUN_MODEL_TESTS=1")
class TestCosyVoiceModel(unittest.TestCase):
    def test_cosyvoice(self):
        # Exercise the public adapter with real reference audio and transcript.
        root = Path(__file__).resolve().parents[2]
        if (os.environ.get("SSUI_COSYVOICE_REQUIRE_ROCM") != "1"
                and (os.environ.get("SSUI_COSYVOICE_DEVICE") or os.environ.get("SSUI_COSYVOICE_MODEL"))):
            artifacts = get_test_data_dir() / "cosyvoice2-artifacts"
            artifacts.mkdir(parents=True, exist_ok=True)
            prompt = Path(os.environ.get("SSUI_COSYVOICE_PROMPT", str(artifacts / "prompt.wav")))
            if not prompt.exists():
                urlretrieve("https://raw.githubusercontent.com/FunAudioLLM/CosyVoice/main/asset/zero_shot_prompt.wav", prompt)
            command = [sys.executable, str(root / "scripts/cosyvoice_smoke.py"),
                       "--prompt", str(prompt), "--prompt-text",
                       os.environ.get("SSUI_COSYVOICE_PROMPT_TEXT", "希望你以后能够做的比我还好呦。"),
                       "--device", os.environ.get("SSUI_COSYVOICE_DEVICE", "auto"),
                       "--output", str(artifacts / "output.wav")]
            model_dir = os.environ.get("SSUI_COSYVOICE_MODEL") or os.environ.get("SSUI_COSYVOICE_MODEL_DIR")
            if model_dir:
                command.extend(["--model", model_dir])
            subprocess.run(command, cwd=root, check=True, timeout=900)
            self.assertGreater((artifacts / "output.wav").stat().st_size, 44)
            return
        model_dir = (os.environ.get("SSUI_COSYVOICE_MODEL_DIR") or os.environ.get("SSUI_COSYVOICE_MODEL")
                     or str(get_test_data_dir() / "cosyvoice"))
        with model_output_dir("cosyvoice") as output:
            command = [sys.executable, str(root / "scripts/probe_cosyvoice.py"),
                       "--model-dir", model_dir, "--output-dir", str(output), "--download"]
            if os.environ.get("SSUI_COSYVOICE_REQUIRE_ROCM") == "1":
                command.append("--require-rocm")
            if os.environ.get("SSUI_COSYVOICE_PROMPT"):
                command.extend(["--prompt", os.environ["SSUI_COSYVOICE_PROMPT"]])
            subprocess.run(command, cwd=root, check=True, timeout=900)
            report = json.loads((Path(output) / "zero_shot.json").read_text(encoding="utf-8"))
            self.assertEqual(report["sample_rate"], 24000)
            self.assertGreater(report["audio_seconds"], 1)
            self.assertGreater(report["rms"], 0)
            self.assertTrue(Path(report["output"]).is_file())
