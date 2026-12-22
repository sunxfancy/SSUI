import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from server import preset_download as dl
from server.routes.model_routes import preset_models


def response(data, start=0, status=206):
    result = MagicMock(status_code=status, headers={"Content-Range": f"bytes {start}-3/4"})
    result.__enter__.return_value = result
    result.iter_content.return_value = iter([data])
    return result


class PresetTest(unittest.IsolatedAsyncioTestCase):
    async def test_catalog(self):
        groups = (await preset_models())["items"]
        self.assertEqual(len(groups), 9)
        self.assertEqual({m["source"] for g in groups for m in g["models"]}, set(dl.PRESETS))
        for group in groups:
            entries = dl.plan(group)
            self.assertTrue(entries)
            self.assertEqual(group["bytes"], sum(e[3] for e in entries))
            for entry in entries:
                self.assertIn(len(entry[-1]), (40, 64))
                self.assertGreaterEqual(len(dl.urls(entry, "cn")), 2)
        self.assertGreater(len(dl.plan(groups[1])), 10)

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "model"
        self.entry = ("a/b", "rev", "model", 4, hashlib.sha256(b"abcd").hexdigest())

    def run_transfer(self, check=lambda: None):
        dl.transfer(self.entry, self.path, "global", "", check, lambda *_: None)

    @patch("server.preset_download.request")
    def test_failover_and_reuse(self, get):
        get.side_effect = [response(b"ab"), response(b"cd", 2)]
        self.run_transfer()
        self.assertEqual(get.call_args.args[1], 2)
        self.assertTrue(get.call_args.args[0].startswith(dl.MIRROR))
        self.run_transfer()
        self.assertEqual(get.call_count, 2)
        self.assertEqual(self.path.read_bytes(), b"abcd")

    @patch("server.preset_download.request")
    def test_ignored_range(self, get):
        self.path.with_suffix(".incomplete").write_bytes(b"ab")
        get.return_value = response(b"abcd", status=200)
        self.run_transfer()
        self.assertEqual(self.path.read_bytes(), b"abcd")

    @patch("server.preset_download.request")
    def test_corrupt(self, get):
        get.side_effect = lambda *_: response(b"zzzz")
        with self.assertRaisesRegex(RuntimeError, "checksum"):
            self.run_transfer()
        self.assertFalse(self.path.exists())

    def test_cancel(self):
        def stop():
            raise InterruptedError()
        with self.assertRaises(InterruptedError):
            self.run_transfer(stop)
        self.assertFalse(self.path.exists())

    async def test_group_queue(self):
        import asyncio
        from types import SimpleNamespace
        from unittest.mock import AsyncMock, Mock
        from server.routes.task_routes import create_download_task, _downloads
        from server.task_service import TaskService

        tasks = TaskService()
        ws = SimpleNamespace(broadcast=AsyncMock(), send_callback=Mock(), send_finish=Mock())
        state = SimpleNamespace(task_service=tasks, model_service=Mock(), websocket_service=ws,
                                resources_dir=str(self.path.parent))
        request = SimpleNamespace(app=SimpleNamespace(state=state))
        args = (request, "preset:cn", "flux", None, "002-flux-preset")
        with patch.object(dl, "download") as download:
            first = await create_download_task(*args)
            second = await create_download_task(*args)
            self.assertEqual(first["task_id"], second["task_id"])
            await asyncio.gather(*_downloads)
            download.assert_called_once()
            self.assertEqual(download.call_args.args[2], "cn")
            self.assertEqual(tasks.get(first["task_id"]).status, "completed")

    @patch("server.preset_download.request")
    def test_speed_test_rejects_unbounded_and_truncated_responses(self, get):
        get.side_effect = [response(b"", status=200), response(b"x"), dl.requests.Timeout()]
        rows = dl.speed_test()
        self.assertTrue(all(row["mbps"] is None for row in rows))
        self.assertEqual({row["host"] for row in rows}, dl.HOSTS)
        for call in get.call_args_list:
            self.assertEqual(call.args[1:], (0, 99999999))
        entry = dl.plan({"models": [{"source": "black-forest-labs/FLUX.2-klein-4B"}]})[0]
        for host in dl.HOSTS:
            self.assertEqual(dl.urls(entry, host)[0].split("/")[2], host)
