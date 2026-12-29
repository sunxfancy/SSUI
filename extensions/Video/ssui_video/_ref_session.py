"""One serialized Ref2VA session per executor. No network listener."""
import atexit
import hashlib
import json
from pathlib import Path
import subprocess
import threading


def session_key(args):
    key = []
    options = iter(args)
    for flag in options:
        if flag == "--dense":
            key.append(flag)
            continue
        value = next(options)
        if flag in ("--seed", "--out"):
            continue
        if flag == "--reference":
            with open(value, "rb") as stream:
                hasher = hashlib.sha256()
                for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                    hasher.update(chunk)
                digest = hasher.digest()
            value = (Path(value).suffix.lower(), digest)
        elif flag in ("--model", "--lora"):
            path = Path(value)
            files = sorted(p for p in path.glob("*/*") if p.is_file()) if path.is_dir() else [path]
            value = (value, [(str(p), p.stat().st_size, p.stat().st_mtime_ns) for p in files])
        key.append((flag, value))
    return key


class RefSession:
    def __init__(self):
        self.lock = threading.RLock()
        self.worker = self.timer = self.key = None

    def close(self):
        with self.lock:
            if self.timer:
                self.timer.cancel()
                self.timer = None
            proc, self.worker = self.worker, None
            if proc:
                proc.stdin.close()
                try:
                    proc.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
                proc.stdout.close()

    def _expire(self):
        with self.lock:
            if self.timer is threading.current_thread():
                self.close()

    def run(self, cmd, cwd, reuse):
        with self.lock:
            if not reuse:
                self.close()
                return subprocess.run(cmd, cwd=cwd, check=True)
            if self.timer:
                self.timer.cancel()
                self.timer = None
            try:
                args = cmd[4:]
                key = session_key(args)
                if not self.worker or self.worker.poll() is not None or key != self.key:
                    self.close()
                    self.worker = subprocess.Popen(
                        cmd[:4] + ["--resident"], cwd=cwd, text=True, encoding="utf-8",
                        errors="replace", stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                    )
                    self.key = key
                proc = self.worker
                proc.stdin.write(json.dumps(args) + "\n")
                proc.stdin.flush()
                for line in proc.stdout:
                    if line.strip() == "SSUI_REF_DONE":
                        break
                    print(line, end="")
                else:
                    raise RuntimeError(f"Ref2VA worker exited ({proc.wait()})")
                self.timer = threading.Timer(120, self._expire)
                self.timer.daemon = True
                self.timer.start()
            except BaseException:
                self.close()
                raise


session = RefSession()
atexit.register(session.close)
