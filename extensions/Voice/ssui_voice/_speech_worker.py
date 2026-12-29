"""Run the optional, version-pinned Python decode loop in a disposable process."""
import io
import json
import os
from pathlib import Path
import secrets
import select
import sys
import wave
from http.server import BaseHTTPRequestHandler, HTTPServer

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ssui_voice._speech import Speech, IsolatedSampler, cpu_sample, Draws


def gpu_sampler():
    import numpy as np
    from ssui_voice._device_sampler import DeviceSampler
    sampler = None
    try:
        sampler = DeviceSampler()
        # Some drivers reject the workgroup only at dispatch time.
        sampler(np.zeros(4097, np.float32), [], Draws(42, 1))
        return sampler
    except (OSError, AttributeError, RuntimeError) as exc:
        if sampler is not None:
            sampler.close()
        print(f"Using isolated GPU sampling after OpenCL failure: {exc}", file=sys.stderr)
        return IsolatedSampler()


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def authorized(self):
        if secrets.compare_digest(self.headers.get("Authorization", ""), self.server.auth):
            return True
        self.send_error(401)
        return False

    def do_GET(self):
        if self.authorized():
            self.send_response(200 if self.path == "/health" else 404)
            self.send_header("Content-Length", "0")
            self.end_headers()

    def do_POST(self):
        if not self.authorized():
            return
        if self.path != "/v1/audio/speech":
            return self.send_error(404)
        request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        seed = int(request["seed"]) & 0xffffffff
        if seed == 0xffffffff:
            seed = secrets.randbits(32)
        limit = int(request["n_predict"])
        if not 1 <= limit <= 2048:
            return self.send_error(400)
        header = io.BytesIO()
        with wave.open(header, "wb") as wav:
            wav.setparams((1, 2, 44100, 0, "NONE", ""))
        raw = bytearray(header.getvalue())
        raw[4:8] = raw[40:44] = b"\xff"*4
        self.send_response(200)
        self.send_header("Content-Type", "audio/wav")
        self.send_header("Transfer-Encoding", "chunked")
        self.end_headers()

        def emit(data):
            self.wfile.write(f"{len(data):x}\r\n".encode() + data + b"\r\n")

        emit(raw)
        self.server.engine.synthesize(request["input"], seed, limit, self.server.sample, emit,
                                      parallel_tower=os.getenv("SSUI_DRAMA3_SERIAL_TOWER") != "1")
        self.wfile.write(b"0\r\n\r\n")
        if int(request["seed"]) & 0xffffffff != 0xffffffff:
            self.server.prepare_seed = seed


def trim_worker():
    # Only used by the dedicated Windows worker, never by the SSUI host.
    import ctypes as c
    trim = c.WinDLL("kernel32").K32EmptyWorkingSet
    trim.argtypes = [c.c_void_p]
    trim.restype = c.c_int
    if not trim(c.c_void_p(-1)):
        print("Unable to trim the speech worker working set", file=sys.stderr)


def run():
    directory, root, pack, sampling = sys.argv[1:5]
    port = int(sys.argv[sys.argv.index("--port")+1])
    sample = gpu_sampler() if sampling in ("gpu", "torch") else cpu_sample
    engine = Speech(Path(directory), Path(root), Path(pack), torch_tower=sampling == "torch",
                    release_pages=trim_worker if os.name == "nt" else None)
    try:
        with HTTPServer(("127.0.0.1", port), Handler) as server:
            server.auth = "Bearer " + os.environ.pop("LLAMA_API_KEY")
            server.engine = engine
            server.sample = sample
            server.timeout = 310
            server.handle_timeout = lambda: setattr(server, "idle", True)
            server.idle = False
            while not server.idle:
                server.prepare_seed = None
                server.handle_request()
                if server.prepare_seed is not None:
                    engine.prepare_prefix(server.prepare_seed,
                                          lambda: bool(select.select([server.socket], [], [], 0)[0]))
    finally:
        engine.close()
        if hasattr(sample, "close"):
            sample.close()


if __name__ == "__main__":
    run()
