import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.code_trust import trusted_extension, INSTALL, BUNDLED
from server.extensions import ExtensionManager
from server.routes.extension_routes import router


class PluginAPITest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "extensions"
        sample = Path(__file__).resolve().parents[1] / "samples/plugins/HelloSSUI"
        self.plugin = self.root / "HelloSSUI"
        shutil.copytree(sample, self.plugin)
        self.manager = ExtensionManager(str(self.root))
        self.app = FastAPI()
        self.app.include_router(router)
        for context in (patch.object(sys, "path", sys.path[:]),
                        patch.object(ExtensionManager, "_instance", self.manager, create=True),
                        patch.dict(os.environ, SSUI_TRUSTED_EXTENSIONS="")):
            context.start()
            self.addCleanup(context.stop)

    def approve(self):
        os.environ["SSUI_TRUSTED_EXTENSIONS"] = os.pathsep.join(map(str, self.root.iterdir()))

    def test_bundled_api_compatibility(self):
        for name in BUNDLED:
            folder = INSTALL / "extensions" / name
            if (folder / "ssextension.yaml").is_file():
                with self.subTest(name=name):
                    self.assertTrue(trusted_extension(folder))

    def test_install_and_call(self):
        self.manager.detectExtensions(self.app)
        client = TestClient(self.app)
        self.assertEqual(client.get("/extension/HelloSSUI/hello").status_code, 404)
        self.approve()
        self.manager.detectExtensions(self.app)
        info = client.get("/api/extensions").json()["HelloSSUI"]
        self.assertEqual(info["api_version"], "1.0")
        self.assertEqual(info["version"], "1.0.0")
        self.assertEqual(client.get("/extension/HelloSSUI/hello?name=Alice").json(),
                         {"message": "Hello, Alice!"})

    def test_failure_does_not_suppress_other_plugins(self):
        cases = {
            "BadYaml": ("[", ""),
            "InvalidName": ("name: bad/path", ""),
            "BadRouter": ("", "app = 3"),
            "Broken": ("", "raise RuntimeError('init failed')"),
            "Exit": ("", "raise SystemExit(1)"),
            "Future": ('api_version: "2.0"', "raise RuntimeError('must not run')"),
            "NewMinor": ('api_version: "1.1"', "raise RuntimeError('must not run')"),
            "Duplicate": ("name: HelloSSUI", ""),
        }
        for name, (manifest, source) in cases.items():
            folder = self.root / ("Z" + name)
            folder.mkdir()
            (folder / "ssextension.yaml").write_text('version: "1"\n' + manifest, encoding="utf8")
            (folder / "extension.py").write_text(source, encoding="utf8")
        legacy = self.root / "Legacy"
        legacy.mkdir()
        (legacy / "ssextension.yaml").write_text('version: "1"\nweb_ui: {dist: ""}', encoding="utf8")
        (legacy / "extension.py").write_text("SDK_VERSION = 1", encoding="utf8")
        self.approve()
        self.manager.detectExtensions(self.app)
        self.assertEqual(set(self.manager.errors), {"Z" + name for name in cases})
        self.assertIn("Unsupported api_version", self.manager.errors["ZFuture"])
        self.assertFalse(trusted_extension(self.root / "ZNewMinor"))
        self.assertNotIn(str(self.root / "ZBroken"), sys.path)
        self.assertEqual(self.manager.extensions["Legacy"].api_version, "1.0")
        client = TestClient(self.app)
        self.assertEqual(set(client.get("/api/extensions").json()), {"Legacy", "HelloSSUI"})
        self.assertEqual(client.get("/extension/HelloSSUI/hello").json(), {"message": "Hello, SSUI!"})
