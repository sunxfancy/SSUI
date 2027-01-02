import hashlib
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image
from server import studio, video_models as vm
from server.video_studio import router
from ss_executor.results import serialize_result
from ssui.base import Video


class VideoStudioTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.data = b"real file bytes"
        self.file = self.root / "test.bin"
        self.url = "/api/studio/video"
        for manager in (
            patch.dict(os.environ, SSUI_MODEL_DIR=tmp.name, SSUI_WAN21_MODEL_DIR=tmp.name),
            patch.dict(vm.FILES, wan21=[("owner/name", "revision", {"test.bin": [
                "test.bin", len(self.data), hashlib.sha256(self.data).hexdigest()]})]),
            patch.dict(vm._tasks, clear=True),
            patch.dict(vm._verified, clear=True),
        ):
            manager.start()
            self.addCleanup(manager.stop)
        app = FastAPI()
        app.include_router(router)
        self.client = TestClient(app)

    def action(self, name):
        result = self.client.post(self.url + "/models/wan21/" + name)
        self.assertEqual(result.status_code, 200, result.text)
        vm._tasks["wan21"]["worker"].join(timeout=5)
        return vm.inventory("wan21")

    def test_corrupt_then_resume_verified_repair(self):
        self.file.write_bytes(b"x" * len(self.data))
        self.assertFalse(self.action("verify")["ready"])
        part = self.file.with_name("test.bin.incomplete")
        part.write_bytes(self.data[:4])
        requested = []
        data = self.data

        class Response:
            status_code = 206
            headers = {"Content-Range": f"bytes 4-{len(data)-1}/{len(data)}"}
            def __enter__(self):
                return self
            def __exit__(self, *args):
                pass
            def iter_content(self, *args):
                yield data[4:]

        def request(url, offset):
            requested.append(offset)
            return Response()

        with patch("server.preset_download.request", request):
            item = self.action("download")
        self.assertEqual(requested, [4])
        self.assertEqual(item["files"][0]["status"], "verified")
        self.assertEqual(self.file.read_bytes(), self.data)
        self.assertFalse(part.exists())

    def test_pause_retains_partial(self):
        import threading
        started = threading.Event()
        resume = threading.Event()

        def transfer(entry, path, mode, preferred, check, report):
            path.with_name("test.bin.incomplete").write_bytes(self.data[:2])
            started.set()
            resume.wait(timeout=5)
            check()

        with patch("server.preset_download.transfer", transfer):
            path = self.url + "/models/wan21/"
            self.client.post(path+"download")
            self.assertTrue(started.wait(2))
            self.assertEqual(self.client.post(path+"verify").status_code, 409)
            other = self.url+"/models/wan22/"
            self.assertEqual(self.client.post(other+"verify").status_code, 200)
            self.assertEqual(vm.inventory("wan22")["task"]["phase"], "queued")
            self.client.post(other+"pause")
            self.assertEqual(vm.inventory("wan22")["task"]["phase"], "paused")
            self.client.post(other+"verify")
            self.client.post(path+"pause")
            resume.set()
            vm._tasks["wan21"]["worker"].join(timeout=5)
            vm._tasks["wan22"]["worker"].join(timeout=5)
            self.assertEqual(vm.inventory("wan22")["task"]["phase"], "incomplete")
        item = vm.inventory("wan21")
        self.assertEqual(item["task"]["phase"], "paused")
        self.assertEqual(item["remaining"], len(self.data)-2)

    def test_validation(self):
        self.assertEqual(self.client.post(self.url+"/models/ltxt/download").status_code, 403)
        self.assertEqual(self.client.post(self.url+"/models/untrusted/download").status_code, 404)
        args = dict(model="wan21", prompt="fox", width=256, height=256, frames=17,
                    seed=3, steps=8, mode="t")
        self.assertEqual(self.client.post(self.url+"/jobs",json=args).status_code, 409)
        self.assertEqual(self.client.post(self.url+"/jobs",json=dict(args, frames=8)).status_code, 422)
        self.assertEqual(self.client.post(self.url+"/jobs",json=dict(args, mode="i")).status_code, 422)
        self.assertEqual(self.client.get(self.url+"/jobs/invalid/video").status_code, 404)
        self.assertEqual(self.client.get(self.url+"/models",headers={"Origin":"https://example.com"}).status_code,403)

    def test_path_output_keeps_bytes_and_metadata(self):
        source = serialize_result(Video("mp4", [Image.new("RGB",(32,32),"blue")]*3), self.root)
        result = serialize_result(Video(path=source["path"], metadata={"audio":True}), self.root)
        self.assertEqual(Path(result["path"]).read_bytes(), Path(source["path"]).read_bytes())
        self.assertTrue(result["metadata"]["audio"])
        with self.assertRaises(ValueError):
            serialize_result(Video(path=str(self.root/"external.mp4")), self.root)

    def test_finished_job_history(self):
        folder = studio.root()/("a"*32)
        folder.mkdir(parents=True)
        (folder/"video.json").write_text('{"prompt":"snow"}')
        (folder/"result.mp4").write_bytes(self.data)
        self.assertEqual(self.client.get(self.url+"/jobs").json()[0]["phase"],"done")
        response=self.client.get(self.url+"/jobs/"+folder.name+"/video")
        self.assertEqual(response.content,self.data)
        self.assertEqual(response.headers["content-type"],"video/mp4")
