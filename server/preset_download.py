"""Verified, resumable downloads for the bundled preset catalog only."""
import hashlib
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import requests
from filelock import FileLock, Timeout

from server.preset_files import PRESETS

HF = "https://huggingface.co"
MIRROR = "https://hf-mirror.com"
MS = "https://modelscope.cn/models"
HOSTS = {base.split("/")[2] for base in (HF, MS, MIRROR)}
MODES = {"auto", "cn", "global"} | HOSTS
POOL = ThreadPoolExecutor(max_workers=4, thread_name_prefix="preset")


def plan(group):
    result = []
    for member in group["models"]:
        repo, revision, files = PRESETS[member["source"]]
        for name, (size, digest) in files.items():
            result.append((repo, revision, name, size, digest))
    return result


def destination(root, entry):
    repo, revision, name, _, _ = entry
    return root / "presets" / repo / revision / name


def urls(entry, mode):
    repo, revision, name, _, _ = entry
    suffix = f"/{repo}/resolve/{revision}/{name}"
    official = HF + suffix
    domestic = [MIRROR + suffix]
    if repo in {"black-forest-labs/FLUX.2-klein-4B", "black-forest-labs/FLUX.1-schnell",
                "RunDiffusion/Juggernaut-XL-v9", "madebyollin/sdxl-vae-fp16-fix",
                "stablediffusionapi/rev-animated"}:
        domestic.insert(0, f"{MS}/{repo}/resolve/master/{name}")
    choices = [official, *domestic] if mode == "global" else [*domestic, official]
    if mode in HOSTS:
        choices.sort(key=lambda url: url.split("/")[2] != mode)
    return choices


def request(url, offset, end=""):
    headers = {"Range": f"bytes={offset}-{end}", "Accept-Encoding": "identity"}
    if url.startswith(HF + "/black-forest-labs/FLUX.1-schnell/"):
        from huggingface_hub import get_token
        token = get_token()
        if token:
            headers["Authorization"] = f"Bearer {token}"
    return requests.get(url, headers=headers, stream=True, timeout=(5, 15))


def fastest(entry):
    def probe(url):
        start = time.monotonic()
        try:
            with request(url, 0, 262143) as response:
                if response.status_code == 206 and response.headers.get("Content-Range") == f"bytes 0-262143/{entry[3]}":
                    if len(next(response.iter_content(262144))) == 262144:
                        return time.monotonic() - start
        except (requests.RequestException, StopIteration):
            pass
        return float("inf")

    candidates = urls(entry, "auto")
    probes = {POOL_PROBES.submit(probe, url): url for url in candidates}
    for future in as_completed(probes):
        if future.result() < float("inf"):
            return probes[future].split("/")[2]
    return ""


POOL_PROBES = ThreadPoolExecutor(max_workers=6, thread_name_prefix="preset-probe")


def matches(path, entry, check):
    size, digest = entry[3:]
    if not path.is_file() or path.stat().st_size != size:
        return False
    h = hashlib.sha256() if len(digest) == 64 else hashlib.sha1(f"blob {size}\0".encode())
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(4 << 20), b""):
            check()
            h.update(chunk)
    return h.hexdigest() == digest


def transfer(entry, target, mode, preferred, check, report):
    repo, _, name, size, _ = entry
    target.parent.mkdir(parents=True, exist_ok=True)
    lock = FileLock(str(target) + ".lock")
    while True:
        check()
        try:
            lock.acquire(timeout=0.3)
            break
        except Timeout:
            continue
    try:
        if matches(target, entry, check):
            report(size, "cache")
            return
        part = target.with_name(target.name + ".incomplete")
        candidates = urls(entry, mode)
        if preferred:
            candidates.sort(key=lambda url: url.split("/")[2] != preferred)
        errors = []
        for url in candidates + candidates[:1]:
            check()
            host = url.split("/")[2]
            offset = part.stat().st_size if part.exists() else 0
            if offset >= size:
                if matches(part, entry, check):
                    part.replace(target)
                    report(size, "cache")
                    return
                part.unlink()
                offset = 0
            try:
                with request(url, offset) as response:
                    if response.status_code == 200:
                        offset = 0
                    elif response.status_code != 206 or response.headers.get("Content-Range") != f"bytes {offset}-{size-1}/{size}":
                        errors.append(f"{host} HTTP {response.status_code}")
                        continue
                    with part.open("ab" if offset else "wb") as stream:
                        for chunk in response.iter_content(512 * 1024):
                            check()
                            if offset + len(chunk) > size:
                                break
                            stream.write(chunk)
                            offset += len(chunk)
                            report(offset, host)
                if matches(part, entry, check):
                    check()
                    part.replace(target)
                    report(size, host)
                    return
                if offset == size:
                    part.unlink()
                    errors.append(f"{host} checksum mismatch")
                else:
                    errors.append(f"{host} incomplete")
            except requests.RequestException as exc:
                errors.append(f"{host} {type(exc).__name__}")
        hint = " Check Hugging Face access and HF_TOKEN." if repo.endswith("FLUX.1-schnell") else ""
        raise RuntimeError(f"{repo}/{name}: " + ", ".join(errors) + hint)
    finally:
        lock.release()


def download(group, root, mode, cancelled, notify):
    entries = plan(group)
    total = sum(e[3] for e in entries)
    amounts = [0] * len(entries)
    guard = threading.Lock()
    stopped = threading.Event()
    last = 0.0

    def check():
        if stopped.is_set() or cancelled():
            raise InterruptedError("Download cancelled")

    def run(i, entry):
        def report(n, host):
            nonlocal last
            with guard:
                amounts[i] = n
                now = time.monotonic()
                if now - last > 0.3 or n == entry[3]:
                    last = now
                    notify(min(99, int(sum(amounts) * 100 / total)), host, entry[2])
        transfer(entry, destination(root, entry), mode, preferred, check, report)

    check()
    missing = [e for e in entries if not destination(root, e).is_file() and e[3] > 262144]
    preferred = fastest(max(missing, key=lambda e: e[3])) if missing and mode == "auto" else ""
    futures = [POOL.submit(run, i, entry) for i, entry in enumerate(entries)]
    try:
        for future in as_completed(futures):
            future.result()
    finally:
        stopped.set()
        for future in futures:
            future.cancel()


def model_root(resources):
    return Path(os.environ.get("SSUI_MODEL_DIR", resources)).expanduser()


_speed_lock = threading.Lock()


def speed_test():
    """Compare the same bounded FLUX transformer range sequentially, without writing weights."""
    if not _speed_lock.acquire(blocking=False):
        return None
    try:
        repo = "black-forest-labs/FLUX.2-klein-4B"
        entry = next(e for e in plan({"models": [{"source": repo}]})
                     if e[2] == "transformer/diffusion_pytorch_model.safetensors")
        results = []
        size = 100_000_000
        for url in urls(entry, "global"):
            row = {"host": url.split("/")[2], "mbps": None, "latency": None}
            results.append(row)
            start = time.monotonic()
            try:
                with request(url, 0, size - 1) as response:
                    if (response.status_code != 206 or
                            response.headers.get("Content-Range") != f"bytes 0-{size-1}/{entry[3]}"):
                        continue
                    count = 0
                    for chunk in response.iter_content(65536):
                        now = time.monotonic()
                        if count == 0:
                            row["latency"] = round((now - start) * 1000)
                        count += len(chunk)
                        if count >= size or now - start > 60:
                            break
                    if count == size:
                        row["mbps"] = round(size / 1e6 / max(0.001, now - start), 2)
            except requests.RequestException:
                continue
        return sorted(results, key=lambda row: row["mbps"] or 0, reverse=True)
    finally:
        _speed_lock.release()
