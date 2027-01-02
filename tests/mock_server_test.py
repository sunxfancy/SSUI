import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from server.mock_server import ROOT, create_mock_app


class MockServerTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.enterContext(patch.dict(os.environ, SSUI_TRUSTED_PROJECTS=str(self.root)))
        (self.root / "ssproject.yaml").touch()
        self.client = self.enterContext(TestClient(create_mock_app(self.root / "mock")))

    def test_script_and_task_events(self):
        script = self.root / "demo.py"
        script.write_text(
            "raise RuntimeError('must not execute')\n"
            "from ssui import workflow, Image as Picture\n"
            "@workflow\ndef run(prompt: str) -> tuple[Picture, str]: pass\n"
        )
        query = {"script_path": str(script), "callable": "run"}
        info = self.client.get("/api/script", params=query).json()
        self.assertEqual(info["root_path"], str(self.root))
        self.assertEqual(info["functions"]["run"], {
            "params": {"prompt": "builtins.str"}, "returns": ["ssui.base.Image", "builtins.str"], "conversation": None,
        })
        self.assertIn("Mock", self.client.post("/api/prepare", params=query).json())
        with self.client.websocket_connect("/ws") as ws:
            self.assertEqual(ws.receive_json()["type"], "uuid")
            result = self.client.post("/api/execute", params=query,
                                      json={"params": {"prompt": "hello"}, "details": {}}).json()
            self.assertIn("hello", result[1])
            self.assertEqual(self.client.get("/file", params=result[0]).headers["content-type"], "image/png")
            events = [ws.receive_json() for _ in range(5)]
            self.assertEqual([e["task"]["progress"] for e in events], [0, 25, 50, 75, 100])
            self.assertEqual(events[-1]["task"], self.client.get("/api/tasks").json()["items"][0])

    def test_flow_and_failure(self):
        flow = self.root / "example.flow"
        shutil.copy(ROOT / "examples/basic/example.flow", flow)
        query = {"script_path": str(flow), "callable": "identity"}
        info = self.client.get("/api/script", params=query).json()
        self.assertEqual(info["functions"]["identity"]["returns"], ["builtins.str"])
        response = self.client.post("/api/execute", params=query,
                                    json={"params": {}, "details": {"Mock": {"fail": True}}})
        self.assertIn("error", response.json())
        self.assertEqual(self.client.get("/api/tasks").json()["items"][0]["status"], "failed")

    def test_config_and_models(self):
        response = self.client.post("/config/", json={"ui": {"theme": "dark"}})
        self.assertEqual(response.json()["ui"]["theme"], "dark")
        self.assertTrue((self.root / "mock/ssui_config.json").exists())
        self.assertTrue(self.client.get("/api/available_models").json())
        self.assertIn("ImageExtension", self.client.get("/api/extensions").json())
        self.assertTrue(self.client.get("/config/opener/.canvas").json())
        self.assertEqual(self.client.get("/api/device").json(), "cpu")
        self.assertEqual(self.client.get("/config/", headers={"origin": "https://other.invalid"}).status_code, 403)

    def test_virtual_model_scan_and_install(self):
        missing = self.root / "no-weights"
        with self.client.websocket_connect("/ws") as ws:
            client = ws.receive_json()["uuid"]
            start = self.client.post(f"/config/scan_models/{client}", json={"scan_dir": str(missing)}).json()
            self.assertEqual(start["type"], "start")
            model = ws.receive_json()["model_found"]
            self.assertFalse(model["installed"])
            self.assertEqual(model["size"], "20 GB")
            self.assertTrue(model["path"].startswith("mock://"))
            result = self.client.post("/config/install_model", json={
                "model_path": model["path"], "create_softlink": True,
            }).json()
            self.assertEqual(result["type"], "success")
            self.assertIn(model["path"], [m["path"] for m in self.client.get("/api/available_models").json()])
        self.assertFalse(missing.exists())
        self.assertEqual([p.name for p in (self.root / "mock").iterdir()], ["ssui_config.json"])

    def test_queue_download_without_files(self):
        response = self.client.post("/api/tasks/download", json={"name": "sample", "repo_id": "mock/demo"})
        self.assertEqual(response.json()["type"], "start")
        self.assertEqual(self.client.get("/api/tasks").json()["items"][0]["status"], "completed")
        self.assertFalse((self.root / "mock").exists())

    def test_offline_download_routes(self):
        self.assertEqual(self.client.get("/api/modelscope/models").json(), [])
        self.assertEqual(self.client.post("/api/preset_models/speed-test").json(), {"items": []})
        for kind in ("preset:auto", "modelscope"):
            result = self.client.post("/api/tasks/download", json={
                "kind": kind, "name": "sample", "repo_id": "mock/demo",
            }).json()
            tasks = self.client.get("/api/tasks").json()["items"]
            task = next(t for t in tasks if t["id"] == result["task_id"])
            self.assertEqual(task["status"], "completed")
        self.assertFalse((self.root / "mock").exists())

    def test_download_callbacks(self):
        with self.client.websocket_connect("/ws") as ws:
            client = ws.receive_json()["uuid"]
            target = self.root / "no-downloads"
            start = self.client.post(f"/api/hf_download/{client}", json={
                "repo_id": "mock/test", "local_dir": str(target),
            }).json()
            self.assertFalse(target.exists())
            events = [ws.receive_json() for _ in range(5)]
            self.assertTrue(all(e["request_uuid"] == start["request_uuid"] for e in events))
            self.assertEqual(events[-2]["download_progress"]["progress"], 100)
            self.assertEqual(events[-1]["type"], "finish")
