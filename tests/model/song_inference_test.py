"""Real local song checkpoints, one process per test via yarn test_on."""
import os
import shutil
import unittest
from pathlib import Path

from tests.utils import should_run_model_tests

PROMPT = "Warm acoustic folk song, female vocals, gentle guitar and piano"
LYRICS = "[verse]\nMorning light across the bay\nSilver sails are on their way\n"


@unittest.skipUnless(should_run_model_tests() and os.getenv("SSUI_REMAINING_ROOT"),
                     "Requires the local full-song checkpoint root")
class SongInference(unittest.TestCase):
    def setUp(self):
        self.root = Path(os.environ["SSUI_REMAINING_ROOT"]).resolve()
        self.output = Path(os.environ.get("SSUI_SONG_OUTPUT", self.root))
        self.output.mkdir(parents=True, exist_ok=True)

    def verify_audio(self, path):
        import numpy as np
        import soundfile as sf
        samples, rate = sf.read(path)
        self.assertGreater(len(samples), rate)
        self.assertTrue(np.isfinite(samples).all())
        self.assertGreater(samples.std(), 1e-5)
        print(path, len(samples) / rate, rate, float(samples.std()))

    def test_ace(self):
        from ssui_audio.AceStep import AceStepModel, generate_ace_step
        model = AceStepModel.load(os.environ["SSUI_ACE_STEP_SOURCE"], device="cuda")
        audio = generate_ace_step(model, "gentle instrumental piano", duration_seconds=10)
        self.verify_audio(audio.path)
        shutil.copyfile(audio.path, self.output / "ace.wav")

    def generate(self, model, filename, lyrics=LYRICS, **kwargs):
        from ssui_audio.song_models import generate_song
        path = self.output / filename
        result = generate_song(model, PROMPT, lyrics, path, **kwargs)
        self.verify_audio(result["output_path"])

    def test_yue(self):
        self.generate("yue2", "yue.flac", source_dir=self.root / "yue-src",
                      checkpoint_dir=self.root / "yue", vae_dir=self.root / "yue-vae")

    def test_heart(self):
        self.generate("heartmula", "heart.mp3", source_dir=os.environ["SSUI_HEARTMULA_SOURCE"],
                      checkpoint_dir=self.root / "heart", duration_seconds=8,
                      dependency_dir=os.environ["SSUI_HEARTMULA_DEPS"])

    def test_diff(self):
        self.generate("diffrhythm", "diff.wav", "[00:05.00]Morning light across the bay\n"
                      "[00:12.00]Silver sails are on their way\n[00:20.00]I will see you soon",
                      source_dir=os.environ["SSUI_DIFFRHYTHM_SOURCE"], dependency_dir=os.environ["SSUI_DIFFRHYTHM_DEPS"])
