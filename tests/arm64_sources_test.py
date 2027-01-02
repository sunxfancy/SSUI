"""Exercise the real git clone and patch lifecycle against an offline fixture."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from dependencies import arm64_sources as sources


class SourceInstallerTest(unittest.TestCase):
    def test_clone_patch_repeat_and_conflict(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            origin = root / "origin"
            origin.mkdir()
            sources.git(origin, "init", "-q")
            original = origin / "demo.py"
            original.write_text("before\n")
            sources.git(origin, "add", "demo.py")
            sources.git(origin, "-c", "user.name=fixture", "-c", "user.email=fixture@example.invalid",
                        "commit", "-qm", "base")
            revision = sources.git(origin, "rev-parse", "HEAD").stdout.strip()
            (root / "fixture.patch").write_bytes(
                b"--- a/demo.py\n+++ b/demo.py\n@@ -1 +1 @@\n-before\n+after\n")
            env = {"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": f"url.{origin.as_uri()}.insteadOf",
                   "GIT_CONFIG_VALUE_0": "https://github.com/ssui/fixture.git"}
            with patch.dict(os.environ, env), patch.object(sources, "PATCHES", root), \
                    patch.dict(sources.MODELS, {"parts": ("ssui/fixture", revision)}):
                managed = root / "managed"
                sources.install("parts", managed)
                sources.install("parts", managed)
                result = managed / "fixture/demo.py"
                self.assertEqual(result.read_text(), "after\n")
                result.write_text("local edit\n")
                with self.assertRaises(subprocess.CalledProcessError):
                    sources.install("parts", managed)
                self.assertEqual(result.read_text(), "local edit\n")
                sources.MODELS["parts"] = ("ssui/fixture", "0" * 40)
                with self.assertRaisesRegex(RuntimeError, "expected"):
                    sources.install("parts", managed)
