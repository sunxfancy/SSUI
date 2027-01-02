import os
from pathlib import Path
import unittest

from tests.utils import model_output_dir, should_run_model_tests


@unittest.skipUnless(should_run_model_tests() and os.getenv("SSUI_LLAMA_TTS"),
                     "Set SSUI_RUN_MODEL_TESTS=1 and SSUI_LLAMA_TTS for Drama 3")
class Drama3ModelTest(unittest.TestCase):
    def test_dialogue(self):
        import soundfile as sf
        import torch
        from ss_executor.sandbox import Sandbox

        example = Path(__file__).resolve().parents[2] / "examples/basic/workflow-drama3.py"
        bundle = Sandbox().execute_file(str(example))
        generate, _, _ = bundle.callables[0]
        if os.getenv("SSUI_DRAMA3_PLACEMENT"):
            bundle.config("Drama 3")["placement"] = os.environ["SSUI_DRAMA3_PLACEMENT"]
        voice = generate("<|speaker:0|> 你听见了吗？\n<|speaker:1|> 听见了，是雨声。")
        audio = voice._audio
        self.assertTrue(torch.isfinite(audio).all())
        self.assertGreater(audio.std().item(), 0.001)
        self.assertGreater(audio.shape[-1], voice.sample_rate)
        with model_output_dir("drama3") as folder:
            sf.write(Path(folder) / "dialogue.wav", audio.T.numpy(), voice.sample_rate)
        print("Drama 3:", audio.shape, voice.sample_rate, "Hz")

    @unittest.skipUnless(os.getenv("SSUI_DRAMA3_BENCH"), "Opt-in consecutive dialogue benchmark")
    def test_consecutive(self):
        import time
        import soundfile as sf
        import numpy as np
        from ss_executor.sandbox import Sandbox
        from ssui_voice._resident import resident
        example = Path(__file__).resolve().parents[2] / "examples/basic/workflow-drama3.py"
        bundle = Sandbox().execute_file(str(example))
        generate, _, _ = bundle.callables[0]
        config = bundle.config("Drama 3")
        from ssui_voice.Drama3 import GenDrama3
        stream = os.getenv("SSUI_DRAMA3_STREAM") == "1"
        prebuffer_ms = int(os.getenv("SSUI_DRAMA3_PREBUFFER_MS", "400"))
        config["placement"] = os.getenv("SSUI_DRAMA3_PLACEMENT", "cpu_moe_all")
        config["quantization"] = os.getenv("SSUI_DRAMA3_VARIANT", "Q4_K_M")
        config["speech_head"] = os.getenv("SSUI_DRAMA3_HEAD", "standard")
        config["expert_cache_mib"] = int(os.getenv("SSUI_DRAMA3_CACHE_MIB", "0"))
        config["cpu_expert_layers"] = int(os.getenv("SSUI_DRAMA3_CPU_LAYERS", "32"))
        config["resident"] = os.environ["SSUI_DRAMA3_BENCH"] == "resident"
        config["reuse_audio"] = os.getenv("SSUI_DRAMA3_REUSE") == "1"
        lines = [
            "<|speaker:0|> 你听见了吗？\n<|speaker:1|> 听见了，是雨声。",
            "<|speaker:0|> 带伞了吗？\n<|speaker:1|> 带了，在包里。",
            "<|speaker:0|> 那我们走吧。\n<|speaker:1|> 好，等我一下。",
        ]
        self.addCleanup(resident.close)
        pid = None
        with model_output_dir("drama3") as folder:
            cases = lines + lines[:1]
            if stream:
                cases.append("\n".join(lines))
            for i, line in enumerate(cases):
                if i and os.getenv("SSUI_DRAMA3_GAP_MS"):
                    time.sleep(float(os.environ["SSUI_DRAMA3_GAP_MS"])/1000)
                if stream and i == len(cases) - 1:
                    config["max_frames"] = 512
                start = time.perf_counter()
                packets = []
                def receive(data, rate):
                    packets.append((time.perf_counter() - start, len(data) / (2 * rate)))
                voice = GenDrama3(config, line, on_pcm=receive) if stream else generate(line)
                elapsed = time.perf_counter() - start
                audio = voice._audio.T.numpy()
                if stream:
                    import json
                    (Path(folder) / f"{i}.json").write_text(json.dumps(packets), encoding="utf-8")
                    played = 0
                    for arrival, duration in packets:
                        played = max(arrival, played) + duration
                    total = sum(duration for _, duration in packets)
                    buffered = 0
                    for start_play, duration in packets:
                        buffered += duration
                        if buffered * 1000 >= prebuffer_ms:
                            break
                    self.assertAlmostEqual(total, len(audio) / voice.sample_rate)
                    self.assertGreater(len(packets), 1)
                    print(f"STREAM first={packets[0][0]:.3f} last={packets[-1][0]:.3f} "
                          f"packets={len(packets)} stall={played-total-packets[0][0]:.3f} "
                          f"rtf={elapsed/total:.3f} prebuffer_ms={prebuffer_ms} buffered_start={start_play:.3f} "
                          f"buffered_stall={max(0, played-total-start_play):.3f}", flush=True)
                if config["resident"]:
                    pid = pid or resident.process.pid
                    self.assertEqual(resident.process.pid, pid)
                print(f"BENCH {i} pid={pid} wall={elapsed:.3f} audio={len(audio)/voice.sample_rate:.3f}", flush=True)
                self.assertTrue(np.isfinite(audio).all() and audio.std() > 0.001)
                sf.write(Path(folder) / f"{i}.wav", audio, voice.sample_rate)

    @unittest.skipUnless(os.getenv("SSUI_DRAMA3_PIPELINE"), "Opt-in warmup and pipeline benchmark")
    def test_pipeline(self):
        import time
        import soundfile as sf
        import numpy as np
        from ssui_voice.Drama3 import GenDrama3
        from ssui_voice._resident import resident
        from ss_executor.sandbox import Sandbox
        example = Path(__file__).resolve().parents[2] / "examples/basic/workflow-drama3.py"
        bundle = Sandbox().execute_file(str(example))
        config = bundle.config("Drama 3")
        config["placement"] = "auto"
        config["resident"] = True
        config["max_frames"] = 512
        text = ("<|speaker:0|> 你听见了吗？\n<|speaker:1|> 听见了，是雨声。\n"
                "<|speaker:0|> 带伞了吗？\n<|speaker:1|> 带了，在包里。\n"
                "<|speaker:0|> 那我们走吧。\n<|speaker:1|> 好，等我一下。")
        self.addCleanup(resident.close)
        start = time.perf_counter()
        warmup = next(fn for fn, _, _ in bundle.callables if fn.__name__ == "warmup_drama3")
        warmup()
        pid = resident.process.pid
        print(f"WARMUP pid={pid} seconds={time.perf_counter()-start:.3f}", flush=True)
        with model_output_dir("drama3") as folder:
            for mode in ("pipeline", "whole", "pipeline_repeat"):
                config["pipeline"] = mode != "whole"
                packets = []
                start = time.perf_counter()
                def receive(data, rate):
                    packets.append((time.perf_counter()-start, len(data)/(2*rate)))
                voice = GenDrama3(config, text, on_pcm=receive)
                elapsed = time.perf_counter()-start
                self.assertEqual(pid, resident.process.pid)
                audio = voice._audio.T.numpy()
                self.assertTrue(np.isfinite(audio).all() and audio.std() > 0.001)
                total = sum(d for _, d in packets)
                self.assertAlmostEqual(total, len(audio)/voice.sample_rate)
                end = buffered = 0
                for arrival, duration in packets:
                    if buffered < 0.4:
                        begin = arrival
                    buffered += duration
                    end = max(end, arrival) + duration
                print(f"PIPE {mode} first={packets[0][0]:.3f} start={begin:.3f} "
                      f"wall={elapsed:.3f} audio={total:.3f} stall={max(0,end-total-begin):.3f}", flush=True)
                sf.write(Path(folder) / f"{mode}.wav", audio, voice.sample_rate)

    @unittest.skipUnless(os.getenv("SSUI_DRAMA3_INCREMENTAL"), "Opt-in incremental speech")
    def test_incremental(self):
        import time
        import soundfile as sf
        from ssui import SSUIConfig
        from ssui_voice.Drama3 import GenDrama3
        from ssui_voice._resident import resident

        self.addCleanup(resident.close)
        config = SSUIConfig()("Drama 3")
        config["placement"] = "hybrid"
        config["cpu_expert_layers"] = 16
        config["expert_cache_mib"] = int(os.getenv("SSUI_DRAMA3_CACHE_MIB", "0"))
        GenDrama3(config, "", warmup_only=True)
        parts = ["<|spe", "aker:0|> 你听", "见了吗？", "<|speaker:", "1|> 听见了，", "是雨声。"]
        received = []
        start = time.perf_counter()

        def source():
            for i, part in enumerate(parts):
                if i == 3:
                    self.assertTrue(received)
                yield part

        def receive(pcm, rate):
            received.append((time.perf_counter()-start, pcm))

        voice = GenDrama3(config, source(), on_pcm=receive)
        self.assertEqual(voice._text, "".join(parts))
        self.assertEqual(voice._audio.shape[-1]*2, sum(len(p) for _, p in received))
        print(f"INCREMENTAL first={received[0][0]:.3f} wall={time.perf_counter()-start:.3f} "
              f"audio={voice._audio.shape[-1]/voice.sample_rate:.3f}")
        with model_output_dir("drama3") as folder:
            sf.write(Path(folder) / "incremental.wav", voice._audio.T.numpy(), voice.sample_rate)

    @unittest.skipUnless(os.getenv("SSUI_DRAMA3_PACK"), "Optional speech projection")
    def test_projection(self):
        import numpy as np
        from ssui_voice._speech import Speech
        args = (Path(os.environ["SSUI_LLAMA_TTS"]).parent, Path(os.environ["SSUI_DRAMA3_DIR"]),
                Path(os.environ["SSUI_DRAMA3_PACK"]))
        full = os.getenv("SSUI_FULL_HEAD") == "1"
        engine = Speech(*args, full=full)
        self.addCleanup(engine.close)
        rows = engine.prompt("<|speaker:0|> 你听见了吗？")
        logits = engine.decode(rows, 0)
        print("PROJECT", rows.shape, logits.shape, logits[:3], flush=True)
        file = args[-1] / "baseline.npy"
        if full:
            np.save(file, logits)
        else:
            np.testing.assert_allclose(logits, np.load(file), atol=1e-4, rtol=1e-4)

    @unittest.skipUnless(os.getenv("SSUI_DRAMA3_PACK"), "Optional Python speech loop")
    def test_speech_loop(self):
        import time
        import soundfile as sf
        import numpy as np
        from ssui_voice._speech import Speech, cpu_sample
        root = Path(os.environ["SSUI_DRAMA3_PACK"])
        engine = Speech(Path(os.environ["SSUI_LLAMA_TTS"]).parent,
                        Path(os.environ["SSUI_DRAMA3_DIR"]), root)
        self.addCleanup(engine.close)
        line = "<|speaker:0|> 你听见了吗？\n<|speaker:1|> 听见了，是雨声。"
        for mode in ("first", "serial", "overlap"):
            packets = []
            start = time.perf_counter()
            def receive(block):
                packets.append((time.perf_counter()-start, block))
            codes = engine.synthesize(line, 42, 256, cpu_sample, receive, mode != "serial")
            samples = np.frombuffer(b"".join(b for _, b in packets), dtype="<i2")
            print(f"RESULT {mode} first={packets[0][0]:.3f} wall={time.perf_counter()-start:.3f} "
                  f"seconds={len(samples)/44100:.3f} frames={len(codes)}", flush=True)
            sf.write(root / f"{mode}.wav", samples, 44100)
            self.assertEqual(len(samples), len(codes)*2048)
            self.assertGreater(samples.std(), 10)
            if mode == "serial":
                baseline = codes
            if mode == "overlap":
                self.assertEqual(codes, baseline)

    @unittest.skipUnless(os.getenv("SSUI_DRAMA3_PACK"), "Optional GPU graph")
    def test_graph_sampler(self):
        import numpy as np
        from ssui_voice._speech import GraphSampler, Draws, cpu_sample
        from ssui_voice._device_sampler import DeviceSampler
        gpu = DeviceSampler() if os.getenv("SSUI_DRAMA3_PROFILE") == "local" else GraphSampler()
        if hasattr(gpu, "close"):
            self.addCleanup(gpu.close)
        one, two = Draws(42, 128), Draws(42, 128)
        inputs = np.random.default_rng(1)
        for i in range(128):
            logits = inputs.standard_normal(4097).astype(np.float32)
            logits[15] += 14 if i % 2 else 0
            history = [14] if i % 2 else []
            self.assertEqual(cpu_sample(logits, history, one), gpu(logits, history, two))
            self.assertEqual(one.index, two.index)

    @unittest.skipUnless(os.getenv("SSUI_DRAMA3_HEAD") == "torch", "Optional ROCm tower")
    def test_tower_replay(self):
        import time
        import torch
        import numpy as np
        from ssui_voice._torch_tower import Tower
        with torch.no_grad():
            tower = Tower(Path(os.environ["SSUI_DRAMA3_DIR"]))
            rows = np.random.default_rng(42).standard_normal((32, 2048), dtype=np.float32)
            tower.request(rows, 42, None, None)
            previous = None
            for position in (32, 33, 511, 512, 2047):
                tower.index = position
                frame, embedding = tower.request(rows[:1], None, 23, previous)
                size = 512 if position < 512 else 2048
                eager = tower.step(size).cpu().numpy()
                np.testing.assert_array_equal(frame, eager[:10])
                np.testing.assert_array_equal(embedding[0], eager[10:])
                self.assertTrue(np.isfinite(embedding).all())
                self.assertTrue(((frame >= 0) & (frame < 4096)).all())
                self.assertEqual(frame[0], 23)
                previous = frame
            tower.request(rows, 42, None, None)
            tower.request(rows[:1], None, 23, None)
            for label, run in (("eager", lambda: tower.step(512)),
                               ("graph", lambda: tower.replay(512))):
                torch.cuda.synchronize()
                start = time.perf_counter()
                for _ in range(50):
                    run()
                torch.cuda.synchronize()
                print(f"TOWER {label} ms={(time.perf_counter()-start)*20:.3f}")

    @unittest.skipUnless(os.getenv("SSUI_DRAMA3_ASR"), "Optional local transcript check")
    def test_asr(self):
        import whisper
        import soundfile as sf
        import scipy.signal
        import torch
        torch.set_num_threads(6)
        asr = whisper.load_model("base", device="cpu")
        for path in os.environ["SSUI_DRAMA3_ASR"].split(os.pathsep):
            data, rate = sf.read(path, dtype="float32")
            samples = scipy.signal.resample_poly(data, 16000, rate)
            text = asr.transcribe(samples, language="zh", temperature=0, fp16=False)["text"]
            print("ASR", path, text, flush=True)
            self.assertTrue(text.strip())

    @unittest.skipUnless(os.getenv("SSUI_DRAMA3_PROFILE"), "Optional backbone graph profile")
    def test_graph_profile(self):
        import time
        import hashlib
        import numpy as np
        from ssui_voice._speech import Speech, IsolatedSampler, cpu_sample
        root = Path(os.environ["SSUI_DRAMA3_PACK"])
        from ssui_voice._device_sampler import DeviceSampler
        sampler = {"gpu": IsolatedSampler, "local": DeviceSampler, "cpu": lambda: cpu_sample}[
            os.environ["SSUI_DRAMA3_PROFILE"]]()
        if hasattr(sampler, "close"):
            self.addCleanup(sampler.close)
        engine = Speech(Path(os.environ["SSUI_LLAMA_TTS"]).parent,
                        Path(os.environ["SSUI_DRAMA3_DIR"]), root)
        self.addCleanup(engine.close)
        line = "<|speaker:0|> 你听见了吗？\n<|speaker:1|> 听见了，是雨声。"
        long = line+"\n<|speaker:0|> 带伞了吗？\n<|speaker:1|> 带了，在包里。\n<|speaker:0|> 那我们走吧。\n<|speaker:1|> 好，等我一下。"
        for i, text in enumerate([line, line, long, line, long, line]):
            samples, packets = [], []
            costs = dict(prompt=0., tower=0., dac=0., backbone=0.)
            def timed_media(state, codes, hidden=None, code=-1):
                t = time.perf_counter()
                result = Speech.media_step(engine, state, codes, hidden, code)
                costs["dac" if hidden is None else "prompt" if code < 0 else "tower"] += time.perf_counter()-t
                return result
            def timed_decode(rows, start):
                t = time.perf_counter()
                result = Speech.decode(engine, rows, start)
                costs["backbone"] += time.perf_counter()-t
                return result
            engine.media_step, engine.decode = timed_media, timed_decode
            def sample(*args):
                before = time.perf_counter()
                result = sampler(*args)
                samples.append((time.perf_counter()-before)*1000)
                return result
            a = engine.lib.perf_context(engine.ctx)
            start = time.perf_counter()
            codes = engine.synthesize(text, 42, 512, sample,
                lambda pcm: packets.append((time.perf_counter()-start, pcm)))
            wall = time.perf_counter()-start
            b = engine.lib.perf_context(engine.ctx)
            pcm = b"".join(p for _, p in packets)
            self.assertEqual(len(pcm), len(codes)*4096)
            print(f"PROFILE {i} first={packets[0][0]:.4f} wall={wall:.4f} audio={len(pcm)/88200:.3f} "
                  f"frames={len(codes)} graphs={b.reused-a.reused} realloc={b.changed-a.changed} "
                  f"sample_ms={np.mean(samples):.4f} median={np.median(samples):.4f} "
                  f"hash={hashlib.sha256(pcm).hexdigest()} prefix={engine.prepared_rows} "
                  + " ".join(f"{k}={v:.4f}" for k,v in costs.items()), flush=True)
            if os.getenv("SSUI_DRAMA3_IDLE") and i < 5:
                before = time.perf_counter()
                engine.prepare_prefix(42, lambda: False)
                print(f"PROFILE idle={time.perf_counter()-before:.4f}", flush=True)
