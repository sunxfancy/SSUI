import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image as PILImage

from ssui import Image, Prompt, Video
from ssui_video import MiniMaxH3


class _Config(dict):
    def is_prepare(self):
        return False


class _CompletedProcess:
    returncode = 0
    stdout = []

    def wait(self):
        return 0


class TestMiniMaxH3Node(unittest.TestCase):
    def _config(self, quantization="nf4"):
        return _Config(
            quantization=quantization,
            num_frames=124,
            num_inference_steps=1,
            height=256,
            width=448,
            seed=7,
        )

    def test_nf4_uses_dedicated_runner_and_keeps_audio_container(self):
        with tempfile.TemporaryDirectory() as root, patch.object(
            MiniMaxH3, "H3_PYTHON", "h3-python"
        ), patch.object(
            MiniMaxH3, "H3_NF4_MODEL_ROOT", "nf4-models"
        ), patch.object(
            MiniMaxH3, "H3_DIFFSYNTH_ROOT", "diffsynth-main"
        ), patch.object(
            MiniMaxH3.subprocess, "Popen"
        ) as popen:
            original_cwd = os.getcwd()
            os.chdir(root)
            try:
                def create_output(command, **_kwargs):
                    output = Path(command[command.index("--output") + 1])
                    output.parent.mkdir(parents=True, exist_ok=True)
                    output.write_bytes(b"mp4")
                    return _CompletedProcess()

                popen.side_effect = create_output
                result = MiniMaxH3._run_h3(
                    self._config(), "t2va", Prompt("a speaking robot")
                )
            finally:
                os.chdir(original_cwd)

        command = popen.call_args.args[0]
        self.assertIsInstance(result, Video)
        self.assertTrue(result.path.endswith(".mp4"))
        self.assertEqual(result.metadata, {"audio": True})
        self.assertEqual(command[1], MiniMaxH3.H3_NF4_RUNNER)
        self.assertIn("--model-root", command)
        self.assertIn("nf4-models", command)
        self.assertIn("--diffsynth-root", command)
        self.assertNotIn("--quantization", command)

    def test_fl2va_passes_first_and_last_keyframes(self):
        first = Image(PILImage.new("RGB", (32, 32), "red"))
        last = Image(PILImage.new("RGB", (32, 32), "blue"))
        with tempfile.TemporaryDirectory() as root, patch.object(
            MiniMaxH3, "H3_PYTHON", "h3-python"
        ), patch.object(MiniMaxH3.subprocess, "Popen") as popen:
            original_cwd = os.getcwd()
            os.chdir(root)
            try:
                def create_output(command, **_kwargs):
                    output = Path(command[command.index("--output") + 1])
                    output.parent.mkdir(parents=True, exist_ok=True)
                    output.write_bytes(b"mp4")
                    return _CompletedProcess()

                popen.side_effect = create_output
                MiniMaxH3._run_h3(
                    self._config(), "fl2va", Prompt("transition"), first, last
                )
            finally:
                os.chdir(original_cwd)

        command = popen.call_args.args[0]
        self.assertIn("--image", command)
        self.assertIn("--last-image", command)


class TestCodecOPSD(unittest.TestCase):
    def test_session_key_tracks_contents_not_temp_paths_or_seed(self):
        from ssui_video._ref_session import session_key

        with tempfile.TemporaryDirectory() as root:
            a, b = Path(root) / "a.png", Path(root) / "b.png"
            a.write_bytes(b"first")
            b.write_bytes(b"first")

            def key(path, seed, prompt="spin", dense=False):
                args = ["--prompt", prompt, "--seed", str(seed), "--out", str(seed)]
                if dense:
                    args += ["--mode", "baseline", "--dense"]
                return session_key(args + ["--reference", str(path)])

            self.assertEqual(key(a, 1), key(b, 2))
            self.assertNotEqual(key(a, 1), key(a, 1, dense=True))
            self.assertNotEqual(key(a, 1), key(a, 1, "zoom"))
            b.write_bytes(b"other")
            self.assertNotEqual(key(a, 1), key(b, 1))

    def test_worker_reuse_and_idle_shutdown(self):
        import sys
        import threading
        from ssui_video._ref_session import RefSession

        session = RefSession()
        self.addCleanup(session.close)
        code = "import sys; [print('SSUI_REF_DONE', flush=True) for line in sys.stdin]"
        cmd = [sys.executable, "-u", "-c", code, "--prompt", "shoe", "--seed"]
        session.run(cmd + ["42"], None, True)
        worker = session.worker
        timer = threading.Timer
        with patch("ssui_video._ref_session.threading.Timer", lambda _, fn: timer(0.2, fn)):
            session.run(cmd + ["43"], None, True)
            self.assertIs(session.worker, worker)
            session.timer.join(timeout=5)
        self.assertIsNone(session.worker)
        self.assertEqual(worker.poll(), 0)

    def test_reference_runtime(self):
        with tempfile.TemporaryDirectory() as root, patch.dict(os.environ, {
            "SSUI_H3_REF_MODEL": root, "SSUI_VIDEO_OUTPUT": root,
        }):
            for name in ("transformer_ref", "processor", "text_encoder", "vae", "scheduler"):
                (Path(root) / name).mkdir()

            def run(cmd, cwd, check):
                self.assertTrue(check)
                self.assertTrue((Path(cwd) / "inference/cli/minimax_h3_ref2va.py").exists())
                self.assertEqual(cmd[0], MiniMaxH3.sys.executable)
                self.assertEqual("--dense" in cmd, runtime == "Dense")
                self.assertTrue(Path(cmd[cmd.index("--reference") + 1]).exists())
                Path(cmd[cmd.index("--out") + 1]).write_bytes(b"fake")

            for runtime in ("Dense", "CodecOPSD"):
                config = _Config(runtime=runtime, keep_alive=False, num_frames=5, num_inference_steps=2,
                                 height=480, width=832, seed=7)
                with patch.object(MiniMaxH3.subprocess, "run", side_effect=run) as invoke, \
                     patch.object(MiniMaxH3.importlib.util, "find_spec", return_value=True):
                    result = MiniMaxH3.H3ReferenceToVideo(
                        config, Prompt("motion"), Image(PILImage.new("RGB", (32, 32))))
                    invoke.assert_called_once()
                    self.assertFalse(result.metadata["audio"])


if __name__ == "__main__":
    unittest.main()
