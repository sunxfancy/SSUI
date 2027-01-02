import json
import tempfile
import unittest
from contextlib import redirect_stdout, redirect_stderr
from io import StringIO
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit
from pathlib import Path

from server.workflow_bundle import check_bundle, export_bundle, import_bundle, main


class WorkflowBundleTest(unittest.TestCase):
    def test_seed_in_details(self):
        data = export_bundle("pass", {}, details={"seed": 17})
        self.assertEqual(data["seed"], 17)
        data["details"]["seed"] = 18
        self.assertIn("seed mismatch", check_bundle(data)["errors"])
        multiple = export_bundle("pass", {"seed": 12}, details={"seed": 17})
        self.assertIsNone(multiple["seed"])

    def test_executor_descriptors(self):
        params = {"items": [{"function": "demo.sample", "params": {
            "seed": {"function": "demo.Integer", "params": {"value": 99}}
        }}]}
        data = export_bundle("pass", params)
        self.assertEqual(data["seed"], 99)
        self.assertEqual(import_bundle(data)[1], params)
        data["environment"]["ssui"] = "0.0.0-test"
        with self.assertRaisesRegex(ValueError, "ssui"):
            import_bundle(data)

    def test_transfer(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            source, target = base / "a", base / "b"
            for directory in (source, target):
                directory.mkdir()
                (directory / "weights.bin").write_bytes(b"weights")
            parameters = {"seed": 42, "prompt": "橙子", "nested": [True, None]}
            script = "raise AssertionError('never execute on import')\r\n"
            data = export_bundle(script, parameters, packages=["pydantic"],
                                 models={"demo": {"version": "1", "path": "weights.bin"}},
                                 model_root=source)
            transferred = json.loads(json.dumps(data))
            self.assertEqual(import_bundle(transferred, target), (script, parameters))
            (target / "weights.bin").write_bytes(b"wrong")
            with self.assertRaisesRegex(ValueError, "SHA256"):
                import_bundle(transferred, target)
            transferred["models"]["demo"]["path"] = "../a/weights.bin"
            with self.assertRaisesRegex(ValueError, "relative"):
                import_bundle(transferred, target)

    def test_incompatible(self):
        data = export_bundle("pass", {"seed": 1})
        data["environment"].update(python="1.2.3", machine="other")
        data["packages"] = {"pydantic": "0", "ssui-no-such-package": "1"}
        data.update(seed=2, script="import os")
        report = check_bundle(data)
        self.assertEqual(len(report["errors"]), 5)
        self.assertEqual(len(report["warnings"]), 1)
        with self.assertRaises(ValueError):
            import_bundle(dict(data, schema_version="future"))

    @patch("server.workflow_bundle.HTTPConnection")
    def test_run(self, connection):
        client = connection.return_value
        response = client.getresponse.return_value
        response.status = 200
        response.read.return_value = b'[1, 2]'
        with tempfile.TemporaryDirectory() as tmp, redirect_stderr(StringIO()), redirect_stdout(StringIO()):
            base = Path(tmp)
            dest = base / "project"
            (base / "source.py").write_text("pass")
            (base / "params").write_text('{"seed":42}')
            (base / "details").write_text('{"node":{"count":1}}')
            bundle = str(base / "share.json")
            main(["export", str(base / "source.py"), bundle, "--callable", "sample",
                  "--parameters", str(base / "params"), "--details", str(base / "details")])
            main(["import", bundle, str(dest), "--trust-script"])
            run = ["run", str(dest)]
            with self.assertRaises(SystemExit):
                main(run)
            connection.assert_not_called()
            run.append("--trust-script")
            with redirect_stdout(StringIO()) as output:
                self.assertEqual(main(run), 0)
                self.assertEqual(json.loads(output.getvalue()), [1, 2])
            connection.assert_called_once_with("127.0.0.1", 7422, timeout=3600)
            method, url, body, headers = client.request.call_args.args
            self.assertEqual((method, urlsplit(url).path), ("POST", "/api/execute"))
            self.assertEqual(parse_qs(urlsplit(url).query), {
                "callable": ["sample"], "script_path": [str(dest.resolve() / "workflow.py")]})
            self.assertEqual(json.loads(body), {"params": {"seed": 42}, "details": {"node": {"count": 1}}})
            response.status = 302
            with self.assertRaises(SystemExit):
                main(run)
            self.assertEqual(client.request.call_count, 2)
            response.status = 200
            response.read.return_value = b'{"error":"untrusted"}'
            with self.assertRaises(SystemExit):
                main(run)

    def test_cli(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            script, bundle, dest = base / "s.py", base / "w.json", base / "restored"
            script.write_bytes(b"pass\r\n")
            self.assertEqual(main(["export", str(script), str(bundle)]), 0)
            self.assertEqual(main(["check", str(bundle)]), 0)
            command = ["import", str(bundle), str(dest)]
            with self.assertRaises(SystemExit):
                main(command)
            self.assertFalse(dest.exists())
            self.assertEqual(main(command + ["--trust-script"]), 0)
            self.assertEqual((dest / "workflow.py").read_bytes(), script.read_bytes())
            self.assertEqual(json.loads((dest / "parameters.json").read_text()), {})
            self.assertTrue((dest / "ssproject.yaml").is_file())
