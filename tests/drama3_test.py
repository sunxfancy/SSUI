import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import torch
import numpy as np
import soundfile as sf

from ssui import SSUIConfig, Voice
from ssui_voice import Drama3


class Drama3Test(unittest.TestCase):
    def test_idle_prefix_interrupt_and_release(self):
        from unittest.mock import Mock
        from ssui_voice._speech import Speech
        engine = Speech.__new__(Speech)
        engine.tower = None
        engine.lib, engine.resources, engine.media_step = Mock(), Mock(), Mock()
        engine.media = 1
        engine.lib.gen_state_init.return_value = 123
        engine._prefix = np.zeros((14, 2048), np.float32)
        engine.prepare_prefix(42, lambda: True)
        engine.lib.gen_state_init.assert_not_called()
        engine.prepare_prefix(42, lambda: engine.media_step.call_count >= 3)
        self.assertEqual(len(engine._ready[2]), 3)
        engine.close()
        engine.lib.gen_state_free.assert_called_once_with(123)

    def setUp(self):
        self.config = SSUIConfig()("Drama 3")

    def test_workflow(self):
        from ss_executor.sandbox import Sandbox
        example = Path(__file__).resolve().parents[1] / "examples/basic/workflow-drama3.py"
        bundle = Sandbox().execute_file(str(example))
        bundle.config.set_prepared()
        generate, inputs, output = bundle.callables[0]
        self.assertEqual(inputs, {"text": str})
        self.assertIs(output, Voice)
        self.assertIsInstance(generate(""), Voice)

    def test_prepare_without_runtime(self):
        self.config.set_prepared()
        self.assertIsInstance(Drama3.GenDrama3(self.config, ""), Voice)
        self.assertEqual(self.config["quantization"]["default"], "Q4_K_M")

    @patch.dict(os.environ, SSUI_DRAMA3_DIR="")
    @patch.object(Drama3._shutil, "which", return_value="llama-tts")
    @patch.object(Drama3._subprocess, "run")
    def test_synthesis(self, run, which):
        for placement, flags in (("layers", ["-ngl", "16"]),
                                 ("cpu_moe_32", ["-ncmoe", "32"]),
                                 ("hybrid", ["-ncmoe", "20"]),
                                 ("cpu_moe_all", ["-cmoe"])):
            self.config["placement"] = placement
            self.config["cpu_expert_layers"] = 20
            text = "你好" if placement == "layers" else "<|speaker:0|> 早。\n<|speaker:1|> 早！"
            def synth(command, **kwargs):
                self.assertEqual(command[-len(flags):], flags)
                self.assertEqual(command[command.index("-ub") + 1], "128")
                self.assertIn("ggml-org/drama-3-GGUF:Q4_K_M", command)
                path = Path(command[command.index("--file") + 1])
                expected = text if text.startswith("<") else "<|speaker:0|> " + text
                self.assertEqual(path.read_text(encoding="utf-8"), expected)
                sf.write(command[command.index("--output") + 1], np.ones(100), 44100)
                return Drama3._subprocess.CompletedProcess(command, 0)
            run.side_effect = synth
            voice = Drama3.GenDrama3(self.config, text)
            self.assertIsInstance(voice._audio, torch.Tensor)
            self.assertEqual(voice.sample_rate, 44100)
            self.assertEqual(voice._audio.shape, (1, 100))

    @patch.dict(os.environ, SSUI_DRAMA3_DIR="")
    @patch.object(Drama3._shutil, "which", return_value="llama-tts")
    @patch.object(Drama3._subprocess, "run")
    def test_runtime_error(self, run, which):
        def fail(command, **kwargs):
            self.assertIn("ggml-org/drama-3-GGUF:Q8_0", command)
            self.assertEqual(command[-2:], ["-ngl", "12"])
            kwargs["stderr"].write(b"insufficient memory")
            return Drama3._subprocess.CompletedProcess(command, 1)

        self.config["quantization"] = "Q8_0"
        self.config["gpu_layers"] = 12
        run.side_effect = fail
        with self.assertRaisesRegex(RuntimeError, "insufficient memory"):
            Drama3.GenDrama3(self.config, "测试")

    def test_local_pair(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, SSUI_DRAMA3_DIR=tmp):
            model = Path(tmp) / "drama-3-Q8_0.gguf"
            model.touch()
            with self.assertRaisesRegex(FileNotFoundError, "mmproj"):
                Drama3._weights("Q8_0")
            projector = Path(tmp) / "mmproj-drama-3-BF16.gguf"
            projector.touch()
            self.assertEqual(Drama3._weights("Q8_0"),
                             ["-m", str(model.resolve()), "--mmproj", str(projector.resolve())])
            with self.assertRaises(ValueError):
                Drama3._weights("unknown")

    def test_resident_lifecycle(self):
        from ssui_voice._resident import ResidentTTS
        from unittest.mock import Mock
        server = ResidentTTS()
        self.addCleanup(server.close)
        starts = []

        def start(args):
            server.args = args
            server.process = Mock()
            server.process.poll.return_value = None
            starts.append(server.process)

        with patch.object(server, "_start", start), patch.object(
                server, "_request", return_value=(200, b"RIFFdata")) as request:
            server.generate(["a"], "one", 1, 64)
            server.generate(["a"], "two", 2, 128)
            self.assertEqual(len(starts), 1)
            self.assertEqual(request.call_args.args[1]["seed"], 2)
            self.assertEqual(request.call_args.args[1]["n_predict"], 128)
            server.generate(["b"], "three", 3, 128)
            starts[0].terminate.assert_called_once()
            self.assertEqual(len(starts), 2)
            request.return_value = (500, b"error")
            with self.assertRaises(RuntimeError):
                server.generate(["b"], "four", 4, 128)
            starts[1].terminate.assert_called_once()
            self.assertIsNone(server.process)

    def test_resident_cache(self):
        from ssui_voice._resident import ResidentTTS
        from unittest.mock import Mock
        server = ResidentTTS()
        self.addCleanup(server.close)
        server.cache_limit = 16
        server.args = ["a"]
        server.process = Mock()
        server.process.poll.return_value = None

        def speak(text, seed=42, frames=64, reuse=True):
            return server.generate(["a"], text, seed, frames, reuse=reuse)

        with patch.object(server, "_request", return_value=(200, b"RIFFdata")) as request:
            speak("a")
            speak("b")
            speak("a")
            speak("c")
            speak("b")
            self.assertEqual(request.call_count, 4)
            self.assertEqual(server.cache_bytes, 16)
            speak("b", frames=128)
            speak("b", seed=43)
            for seed in (-1, 0xFFFFFFFF):
                speak("b", seed)
                speak("b", seed)
            self.assertEqual(request.call_count, 10)
            speak("b", reuse=False)
            self.assertFalse(server.cache)
            speak("a")
            server.close()
            self.assertEqual(server.cache_bytes, 0)

    def test_streaming_wav(self):
        import io
        import wave
        from ssui_voice._resident import ResidentTTS

        samples = np.arange(4200, dtype="<i2").tobytes()
        buf = io.BytesIO()
        with wave.open(buf, "wb") as wav:
            wav.setparams((1, 2, 44100, 0, "NONE", ""))
            wav.writeframes(samples)
        raw = bytearray(buf.getvalue())
        raw[4:8] = raw[40:44] = b"\xff" * 4
        response = io.BytesIO(raw)
        chunks = []

        def consume(data, rate):
            self.assertEqual(rate, 44100)
            if not chunks:
                self.assertLess(response.tell(), len(raw))
            chunks.append(data)

        result = ResidentTTS._stream(response, consume)
        self.assertEqual(b"".join(chunks), samples)
        self.assertEqual(result, buf.getvalue())

    def test_stream_bypasses_reuse(self):
        from ssui_voice._resident import ResidentTTS
        from unittest.mock import Mock
        server = ResidentTTS()
        self.addCleanup(server.close)
        server.args = ["server"]
        server.process = Mock()
        server.process.poll.return_value = None
        with patch.object(server, "_request", return_value=(200, b"RIFFdata")) as request:
            for _ in range(2):
                server.generate(server.args, "hello", 42, 64, reuse=True, on_pcm=Mock())
            self.assertEqual(request.call_count, 2)
            self.assertTrue(request.call_args.args[1]["stream"])
            self.assertEqual(request.call_args.args[1]["response_format"], "wav")

    def test_playback_prebuffer_and_short_tail(self):
        import sys
        from unittest.mock import Mock, MagicMock
        from ssui_voice._resident import play_stream

        for size in (200, 1000):
            device = MagicMock()
            stream = device.RawOutputStream.return_value.__enter__.return_value
            server = Mock()
            def generate(*args, on_pcm):
                on_pcm(bytes(100), 1000)
                stream.write.assert_not_called()
                on_pcm(bytes(size - 100), 1000)
                return b"audio"

            server.generate.side_effect = generate
            with patch.dict(sys.modules, {"sounddevice": device}):
                self.assertEqual(play_stream(server, [], "test", 42, 64, 400), b"audio")
            stream.write.assert_called_once_with(bytes(size))

    def test_auto_placement(self):
        from ssui_voice._placement import choose_layers, auto_args
        self.assertEqual([choose_layers(x) for x in
                          (30000, 29999, 28000, 27999, 23000, 16000, 12000, 5000)],
                         [0, 4, 4, 8, 16, 32, "all", None])
        with patch("ssui_voice._placement.os.name", "nt"), patch(
                "ssui_voice._placement.subprocess.check_output",
                side_effect=["Vulkan0: AMD (32624 MiB, 30500 MiB free)", str(2100 * 1048576)]):
            self.assertEqual(auto_args("llama-server")[-2:], ["-ncmoe", "0"])
        with patch("ssui_voice._placement.os.name", "nt"), patch(
                "ssui_voice._placement.subprocess.check_output",
                side_effect=["Vulkan0: AMD (32624 MiB, 29716 MiB free)", str(27000 * 1048576)]):
            with self.assertRaisesRegex(RuntimeError, "Free VRAM"):
                auto_args("llama-server")

    def test_pipeline(self):
        import io
        from unittest.mock import Mock
        from ssui_voice._resident import ResidentTTS
        turns = Drama3._turns("<|speaker:0|> 早。\n<|speaker:1|> 早！带伞了吗？")
        self.assertEqual(turns, ["<|speaker:0|> 早。\n<|speaker:1|> 早！", "<|speaker:1|> 带伞了吗？"])
        server = ResidentTTS()
        self.addCleanup(server.close)
        server.args = ["server"]
        server.process = Mock()
        server.process.poll.return_value = None
        received = []

        def request(path, payload, on_pcm):
            on_pcm(bytes([len(received)+1, 0]), 44100)
            return 200, b"RIFFdata"

        with patch.object(server, "_request", side_effect=request):
            output = server.generate(server.args, turns, 42, 64,
                                     on_pcm=lambda data, rate: received.append(data))
        data, rate = sf.read(io.BytesIO(output), dtype="int16")
        self.assertEqual(rate, 44100)
        self.assertEqual(data.tolist(), [1, 2])

    def test_fragment_boundaries(self):
        transcript = []
        source = iter(["<|spe", "aker:2|> 你好！", "还在", "吗？<|speaker:", "1|> 在"])
        turns = Drama3._incremental(source, transcript)
        self.assertEqual(next(turns), "<|speaker:2|> 你好！")
        self.assertEqual(len(transcript), 2)
        self.assertEqual(list(turns), ["<|speaker:2|> 还在吗？", "<|speaker:1|> 在"])
        with self.assertRaises(TypeError):
            list(Drama3._incremental([b"bytes"], []))

    def test_local_mixed(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, SSUI_DRAMA3_DIR=tmp):
            model = Path(tmp) / "mixed.gguf"
            model.touch()
            (Path(tmp) / "mmproj-drama-3-BF16.gguf").touch()
            compact = Path(tmp) / "drama-3-Q3_COMPACT.gguf"
            compact.touch()
            self.assertEqual(Drama3._weights("Q3_COMPACT")[1], str(compact.resolve()))
            with patch.dict(os.environ, SSUI_DRAMA3_Q3_FILE=str(model)):
                self.assertEqual(Drama3._weights("Q3_EXPERT")[1], str(model.resolve()))

    @patch.dict(os.environ, SSUI_DRAMA3_DIR="")
    @patch.object(Drama3._shutil, "which", return_value="llama-server")
    def test_expert_cache(self, which):
        self.config["placement"] = "hybrid"
        self.config["cpu_expert_layers"] = 0
        self.config["expert_cache_mib"] = 2048
        with self.assertRaisesRegex(ValueError, "experts"):
            Drama3.GenDrama3(self.config, "你好", on_pcm=lambda *_: None)
        self.config["cpu_expert_layers"] = 16
        with patch("ssui_voice._resident.resident.generate") as generate:
            Drama3.GenDrama3(self.config, "", warmup_only=True)
            command = generate.call_args.args[0]
            self.assertEqual(command[command.index("--moe-cache-mib") + 1], "2048")

    @patch.object(Drama3._shutil, "which", return_value="llama-server.exe")
    def test_speech_worker_selection(self, which):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, SSUI_DRAMA3_DIR=tmp):
            for name in ("drama-3-Q4_K_M.gguf", "mmproj-drama-3-BF16.gguf"):
                (Path(tmp) / name).touch()
            self.config["speech_head"] = "gpu"
            with self.assertRaisesRegex(ValueError, "hybrid"):
                Drama3.GenDrama3(self.config, "你好")
            self.config["placement"] = "hybrid"
            self.config["cpu_expert_layers"] = 0
            with patch("ssui_voice._resident.resident.generate") as generate:
                Drama3.GenDrama3(self.config, "", warmup_only=True)
                args = generate.call_args.args[0]
                self.assertEqual(Path(args[2]).name, "_speech_worker.py")
                self.assertEqual(args[-1], "gpu")
