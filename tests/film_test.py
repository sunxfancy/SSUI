from tempfile import TemporaryDirectory
from unittest import TestCase
from fastapi import FastAPI
from fastapi.testclient import TestClient
from server.film import mount_film
from unittest.mock import patch, AsyncMock
from pathlib import Path


class FilmTest(TestCase):
    def test_cinema_uses_identity_not_preview_pixels(self):
        import importlib.util
        import io
        import json
        from zipfile import ZipFile
        from PIL import Image
        from server.film_jobs import Job, parameters

        spec = importlib.util.spec_from_file_location(
            "film_control", "extensions/Video/ssui_video/FilmControl.py")
        control = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(control)
        with TemporaryDirectory() as tmp, patch.dict("os.environ",
                SSUI_WAN21_MODEL_DIR=tmp, SSUI_WAN_VACE_DIR=tmp):
            root = Path(tmp)
            (root / "diffusion_pytorch_model.safetensors").touch()
            assets = root / "assets"
            assets.mkdir()
            guide, actor = "a"*64, "b"*64
            job = Job(kind="wan",key="c"*40,session="x"*40,epoch=1,prompt="platform",
                      guidance=dict(mode="cinema",asset=guide,strength=1.1,pose_weight=.75),
                      snapshot=dict(index=0,sequence={"clips":[{"start":0,"end":12}]}))
            with ZipFile(assets/guide, "w") as z:
                z.writestr("camera.json", json.dumps(dict(version=1,samples=[
                    {"frame":f} for f in [0,3,6,9,11]])))
                for ch,color in [("pose","red"),("depth","gray")]:
                    buf=io.BytesIO()
                    Image.new("RGB",(960,540),color).save(buf,"PNG")
                    for i in range(5):
                        z.writestr(f"{ch}/{i}.png",buf.getvalue())
            with self.assertRaisesRegex(ValueError,"参考图"):
                parameters(job,root)
            Image.new("RGB",(128,256),"yellow").save(assets/actor,"PNG")
            job.guidance.reference=actor
            _,fn,args,_=parameters(job,root)
            self.assertEqual(fn,"controlled_wan21")
            result=control.read_controls(args["guide"],args["mode"],5,(512,288),
                        args["start"],args["end"],args["strength"],args["pose_weight"],
                        args["redraw"],args["reference"])
            self.assertNotIn("input_video",result)
            self.assertEqual(result["vace_reference_image"].getpixel((256,144)),(255,255,0))
            self.assertEqual(len(result["vace_pose_video"]),5)
            self.assertEqual(result["vace_video"][0].getpixel((0,0)),(128,128,128))
            job.guidance.redraw=.35
            with self.assertRaisesRegex(ValueError,"RGB"):
                parameters(job,root)

    def test_ssui_host(self):
        from server.app import create_app
        from tests.mocks import (MockConfigService, MockModelService, MockScriptService,
                                 MockWebSocketService, MockTaskScheduler)
        with TemporaryDirectory() as root, patch.dict("os.environ", SSUI_FILM_ROOT=root, SSUI_FILM_TOKEN=""):
            app = create_app(config_service=MockConfigService(), model_service=MockModelService(),
                             scheduler=MockTaskScheduler(), script_service=MockScriptService(),
                             websocket_service=MockWebSocketService())
            client = TestClient(app)
            self.assertEqual(client.get("/api/film").json(), [])
            self.assertEqual(str(app.url_path_for("film_studio", path="index.html")),
                             "/film_studio/index.html")
            if Path("frontend/film_studio/dist/index.html").exists():
                self.assertIn("Film Studio", client.get("/film_studio/").text)

    @patch.dict("os.environ", SSUI_FILM_TOKEN="")
    def test_transfer(self):
        with TemporaryDirectory() as root:
            app = FastAPI()
            mount_film(app, root)
            client = TestClient(app)
            a, b = "a"*32, "b"*32
            data = {"name": "Ring", "format": 1}
            pid = client.post("/api/film", json=dict(session=a, data=data)).json()["id"]

            def post(session, action, **extra):
                return client.post(f"/api/film/{pid}/{action}", json=dict(session=session, **extra))

            self.assertTrue(post(a, "open").json()["edit"])
            self.assertFalse(post(b, "open").json()["edit"])
            post(b, "ask")
            candidate = post(a, "poll", epoch=1).json()["candidate"]
            save = dict(epoch=1, rev=1, key="1", data=data)
            for _ in range(2):
                self.assertEqual(post(a, "save", **save).json()["rev"], 2)
            self.assertFalse(post(a, "grant", epoch=1, candidate=candidate).json()["edit"])
            self.assertTrue(post(b, "poll", epoch=2).json()["edit"])
            self.assertEqual(post(a, "save", **save).status_code, 409)
            self.assertEqual(post(a, "release", epoch=1).status_code, 409)

    @patch.dict("os.environ", SSUI_FILM_TOKEN="test")
    def test_media_and_jobs(self):
        with TemporaryDirectory() as root:
            app = FastAPI()
            mount_film(app, root)
            client = TestClient(app)
            self.assertEqual(client.get("/api/film").status_code, 401)
            client.headers.update({"X-Film-Token": "test"})
            session = "1" * 40
            pid = client.post("/api/film", json=dict(session=session, data={"format":1,"name":"A"})).json()["id"]
            url = f"/api/film/{pid}"
            client.post(url + "/open", json={"session":session})
            headers = {"session":session,"epoch":"1"}
            media = client.put(url+"/media", headers=headers, content=b"test").json()["asset"]
            self.assertEqual(client.get("/api/film/media/"+media).content,b"test")
            service = app.state.script_service = AsyncMock()
            service.prepare_script.return_value = {}
            service.execute_script.return_value = [{"type":"video","path":str(Path(root)/"assets"/media)}]
            job = dict(session=session,epoch=1,key="a"*40,kind="wan",prompt="room",
                       snapshot={"sequence":{"clips":[{"start":48,"end":72}]},"index":0})
            for _ in range(2):
                self.assertEqual(client.post(url+"/jobs",json=job).status_code,200)
            service.execute_script.assert_awaited_once()
            self.assertEqual(client.get(url+"/jobs").json()[0]["result"],media)
            with patch.dict("os.environ", SSUI_FILM_LLM=""):
                client.post(url+"/jobs",json=dict(job,key="b"*40,kind="director"))
                self.assertEqual(client.get(url+"/jobs").json()[0]["state"],"failed")
            with patch.dict("os.environ", SSUI_FILM_LLM=root):
                service.execute_script.return_value = ["[2,1,3]",[]]
                client.post(url+"/jobs",json=dict(job,key="c"*40,kind="director"))
                self.assertEqual(client.get(url+"/jobs").json()[0]["result"],"[2,1,3]")

    def test_guidance_is_explicit_and_content_addressed(self):
        from server.film_jobs import Job, parameters
        from pydantic import ValidationError
        with TemporaryDirectory() as tmp, patch.dict("os.environ", SSUI_WAN21_MODEL_DIR="local",
                                                     SSUI_WAN_VACE_DIR=""):
            root = Path(tmp)
            args = dict(session="x"*40, epoch=1, key="f"*40, kind="wan", seed=0,
                        prompt="room", snapshot={"sequence":{"clips":[{"start":48,"end":72}]},"index":0})
            with self.assertRaises(ValidationError):
                Job(**args, guidance=dict(mode="pose", asset="../secret", strength=1))
            job = Job(**args, guidance=dict(mode="both", asset="a"*64, strength=1))
            with self.assertRaisesRegex(ValueError, "VACE"):
                parameters(job, root)
            (root/"assets").mkdir()
            (root/"assets"/job.guidance.asset).touch()
            (root/"diffusion_pytorch_model.safetensors").touch()
            with patch.dict("os.environ", SSUI_WAN_VACE_DIR=tmp):
                _, fn, params, settings = parameters(job, root)
                self.assertEqual(fn, "controlled_wan21")
                self.assertEqual(params["mode"], "both")
                self.assertEqual(settings["Generate Video"]["num_frames"], 9)
                self.assertEqual(settings["Generate Video"]["seed"], 0)
                # Windows TEMP may use an 8.3 alias while the workflow receives a resolved path.
                expected = (root / "assets" / job.guidance.asset).resolve(strict=True)
                self.assertEqual(Path(params["guide"]), expected)
                job.snapshot["sequence"]["clips"][0]["end"] = 999
                with self.assertRaises(ValueError):
                    parameters(job, root)
