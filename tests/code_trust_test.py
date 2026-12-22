import asyncio
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.code_trust import require_script, trusted_extension
from server.contract_app import create_contract_app
from server.extensions import ExtensionManager
from server.script_service import ScriptService
from ss_executor.__main__ import Executor, convert_task_param
from ss_executor.model import Task


class TrustTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.script = self.root / "code.py"
        self.script.write_text("raise RuntimeError()", encoding="utf8")
        (self.root / "ssproject.yaml").touch()
        env = patch.dict(os.environ, SSUI_TRUSTED_PROJECTS="", SSUI_TRUSTED_EXTENSIONS="")
        env.start()
        self.addCleanup(env.stop)

    def test_unapproved_project_never_runs(self):
        service = ScriptService(None)
        script = str(self.script)
        for reply in [service.get_script_functions(script),
                      asyncio.run(service.prepare_script(script, "run")),
                      asyncio.run(service.execute_script(script, "run", {}, {})),
                      service.compile_flow(str(self.root / "x.flow"))]:
            self.assertIn("SSUI_TRUSTED_PROJECTS", reply["error"])
        with self.assertRaises(PermissionError):
            Executor()._execute_task(Task(script=script, callable="run"))
        os.environ["SSUI_TRUSTED_PROJECTS"] = str(self.root)
        self.assertEqual(require_script(script), script)
        with self.assertRaises(PermissionError):
            require_script(self.root / ".." / "outside.py")
        with self.assertRaises(PermissionError):
            Executor()._execute_task(Task(script=script, callable="run", use_sandbox=False))

    def test_descriptor_allowlist(self):
        for name in ["os.getcwd", "ssui.base.Image.__init__", "ssui_unknown.Module.Model.load"]:
            with self.assertRaises(PermissionError):
                convert_task_param({"items": [{"function": name}]})

    def test_extension_approval_is_specific(self):
        folder = self.root / "Image"
        folder.mkdir()
        manifest = folder / "ssextension.yaml"
        manifest.write_text("version: '1'\nserver:\n  main: ../code.py\n", encoding="utf8")
        manager = ExtensionManager(str(self.root))
        manager.loadExtension(str(manifest), folder.name)
        self.assertEqual(manager.extensions, {})
        os.environ["SSUI_TRUSTED_EXTENSIONS"] = str(folder)
        self.assertFalse(trusted_extension(folder))  # Invalid main also blocks executor SDK discovery.
        with self.assertRaises(PermissionError):
            manager.loadExtension(str(manifest), folder.name)

    def test_protected_writes_and_origin(self):
        app = create_contract_app()
        app.state.script_service = ScriptService(None)
        client = TestClient(app)
        query = {"script_path": str(self.script)}
        os.environ["SSUI_TRUSTED_PROJECTS"] = str(self.root)
        save = {"path": str(self.script), "content": "pass"}
        for headers in ({"origin": "https://example.org"}, {"host": "example.org"}):
            self.assertEqual(client.get("/api/script", params=query, headers=headers).status_code, 403)
            self.assertEqual(client.post("/files/upload_json", json=save, headers=headers).status_code, 403)
        self.assertEqual(client.post("/files/upload_json", json=save).status_code, 403)
        save["expected_version"] = client.get("/file/text", params={"path": str(self.script)}).json()["version"]
        self.assertEqual(client.post("/files/upload_json", json=save, headers={"origin": "tauri://localhost"}).status_code, 200)
        for name in ("../file.png", "code.py"):
            self.assertEqual(client.post("/files/upload", params=query, files={"file": (name, b"")}).status_code, 400)
        uploaded = client.post("/files/upload", params=query, files={"file": ("demo.png", b"png")})
        self.assertTrue(uploaded.json()["success"])
