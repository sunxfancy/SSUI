"""One private loopback TTS server per SSUI executor."""
import atexit
from collections import OrderedDict
import hashlib
import io
import wave
from http.client import HTTPConnection
import json
import os
import secrets
import socket
import subprocess
import tempfile
import threading
import time


class ResidentTTS:
    cache_limit = 32 * 1024 * 1024

    def __init__(self):
        self.lock = threading.RLock()
        self.process = self.timer = self.log = None
        self.cache = OrderedDict()
        self.cache_bytes = 0

    def close(self):
        with self.lock:
            self.cache.clear()
            self.cache_bytes = 0
            if self.timer:
                self.timer.cancel()
                self.timer = None
            if self.process and self.process.poll() is None:
                self.process.terminate()
                try:
                    self.process.wait(5)
                except subprocess.TimeoutExpired:
                    self.process.kill()
                    self.process.wait()
            self.process = None
            if self.log:
                self.log.close()
                self.log = None

    @staticmethod
    def _stream(response, on_pcm):
        # llama.cpp uses an unknown WAV length until EOF. Rebuild a sized
        # header for Voice while forwarding complete samples immediately.
        output = io.BytesIO()
        with wave.open(response, "rb") as source, wave.open(output, "wb") as wav:
            rate = source.getframerate()
            if source.getnchannels() != 1 or source.getsampwidth() != 2:
                raise RuntimeError("Drama 3 requires mono PCM16 WAV")
            wav.setparams((1, 2, rate, 0, "NONE", ""))
            while pcm := source.readframes(1024):
                if len(pcm) % 2:
                    raise RuntimeError("Truncated Drama 3 PCM sample")
                on_pcm(pcm, rate)
                wav.writeframesraw(pcm)
            if not wav.getnframes():
                raise RuntimeError("Empty Drama 3 stream")
        return output.getvalue()

    def _request(self, path, data=None, on_pcm=None):
        conn = HTTPConnection("127.0.0.1", self.port, timeout=600 if data else 5)
        try:
            conn.request("POST" if data else "GET", path,
                         json.dumps(data) if data else None,
                         {"Authorization": "Bearer " + self.key, "Content-Type": "application/json"})
            response = conn.getresponse()
            if response.status == 200 and data and (on_pcm is not None or self.python_worker):
                return 200, self._stream(response, on_pcm or (lambda *_: None))
            return response.status, response.read()
        finally:
            conn.close()

    def _start(self, args):
        self.args = args
        self.python_worker = len(args) > 2 and args[2].endswith("_speech_worker.py")
        if args[-1] == "--ssui-auto":
            from ._placement import auto_args
            args = args[:-1] + auto_args(args[0])
        self.key = secrets.token_hex(32)
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self.port = s.getsockname()[1]
        self.log = tempfile.TemporaryFile()
        self.process = subprocess.Popen(
            [*args, "--port", str(self.port)] if self.python_worker else
            [*args, "--host", "127.0.0.1", "--port", str(self.port), "--no-ui",
             "-np", "1", "--sleep-idle-seconds", "300"],
            env=dict(os.environ, LLAMA_API_KEY=self.key), stdout=self.log, stderr=self.log,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        deadline = time.monotonic() + 1800
        while time.monotonic() < deadline:
            if self.process.poll() is not None:
                self.log.seek(max(0, self.log.tell() - 1800))
                raise RuntimeError(self.log.read().decode(errors="replace"))
            try:
                if self._request("/health")[0] == 200:
                    return
            except OSError:
                pass
            time.sleep(0.2)
        raise TimeoutError("Drama 3 server did not become ready")

    def _expire(self):
        with self.lock:
            if self.timer is threading.current_thread():
                self.close()

    def generate(self, args, text, seed, frames, *, reuse=False, on_pcm=None):
        if not isinstance(text, str):
            # Do not hold the inference lock while waiting for a text producer.
            return self._sequence(args, text, seed, frames, on_pcm)
        with self.lock:
            if self.timer:
                self.timer.cancel()
                self.timer = None
            try:
                if not self.process or self.process.poll() is not None or args != self.args:
                    self.close()
                    self._start(args)
                # Model and placement are fixed for this server's lifetime.
                if not reuse:
                    self.cache.clear()
                    self.cache_bytes = 0
                cacheable = reuse and on_pcm is None and 0 <= seed < 0xFFFFFFFF
                key = (hashlib.sha256(text.encode()).digest(), seed, frames)
                if cacheable and key in self.cache:
                    self.cache.move_to_end(key)
                    body = self.cache[key]
                else:
                    payload = dict(input=text, seed=seed, n_predict=frames, response_format="wav")
                    if on_pcm is not None:
                        payload["stream"] = True
                    status, body = self._request("/v1/audio/speech", payload, on_pcm=on_pcm)
                    if status != 200 or not body.startswith(b"RIFF"):
                        raise RuntimeError(f"Drama 3 HTTP {status}: {body[:500]!r}")
                    if cacheable and len(body) <= self.cache_limit:
                        while self.cache_bytes + len(body) > self.cache_limit:
                            self.cache_bytes -= len(self.cache.popitem(last=False)[1])
                        self.cache[key] = body
                        self.cache_bytes += len(body)
                self.timer = threading.Timer(300, self._expire)
                self.timer.daemon = True
                self.timer.start()
                return body
            except BaseException:
                self.close()
                raise

    def _sequence(self, args, turns, seed, frames, on_pcm):
        samples = io.BytesIO()
        rate = None

        def receive(pcm, hz):
            nonlocal rate
            if rate is None:
                rate = hz
            if hz != rate:
                raise RuntimeError("Drama 3 changed sample rate between turns")
            samples.write(pcm)
            if on_pcm is not None:
                on_pcm(pcm, hz)

        for turn in turns:
            self.generate(args, turn, seed, frames, on_pcm=receive)
        if rate is None:
            raise ValueError("Drama 3 requires non-empty speech text")
        output = io.BytesIO()
        with wave.open(output, "wb") as wav:
            wav.setparams((1, 2, rate, 0, "NONE", ""))
            wav.writeframes(samples.getbuffer())
        return output.getvalue()


resident = ResidentTTS()
atexit.register(resident.close)


def play_stream(server, args, text, seed, frames, prebuffer_ms):
    """Play on the executor host without blocking the HTTP reader on device writes."""
    from collections import deque
    from concurrent.futures import ThreadPoolExecutor
    from contextlib import ExitStack
    import sounddevice as sd

    with ExitStack() as devices, ThreadPoolExecutor(max_workers=1) as worker:
        device = None
        writes = deque()
        pending = bytearray()
        started = False

        def receive(pcm, rate):
            nonlocal device, started
            while writes and writes[0].done():
                writes.popleft().result()
            if device is None:
                device = devices.enter_context(sd.RawOutputStream(
                    samplerate=rate, channels=1, dtype="int16"))
            if not started:
                pending.extend(pcm)
                if len(pending) * 1000 < 2 * rate * prebuffer_ms:
                    return
                started = True
                pcm = bytes(pending)
                pending.clear()
            writes.append(worker.submit(device.write, pcm))

        wav = server.generate(args, text, seed, frames, on_pcm=receive)
        if pending:
            writes.append(worker.submit(device.write, bytes(pending)))
        for write in writes:
            write.result()
        return wav
