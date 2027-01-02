"""Pinned inference checkouts for the Windows ARM64 CUDA environment."""
import argparse
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
SOURCES = ROOT / ".build/arm64-sources"
PATCHES = ROOT / "dependencies/patches/arm64-cuda"
MODELS = {
    "parts": ("Tencent-Hunyuan/Hunyuan3D-Part", "e96be065375438962375b55326416291342958a7"),
    "holo": ("VAST-AI-Research/HoloPart", "48dd632c9a7412e6688573bb4f153e0ade7e7325"),
    "h3": ("modelscope/DiffSynth-Studio", "7731c85a50dd2c2fed929444baf130762678694b"),
    "diff": ("ASLP-lab/DiffRhythm", "28ad63c0f096fe2ee258bcabbcf081d5d9366afd"),
    "heart": ("HeartMuLa/heartlib", "4406d1edaddbc0e0adcc94c1206e49c355be6f75"),
    "ace": ("ace-step/ACE-Step-1.5", "2e59c9d00d62c86ddb3d3b779203a20663f001f7"),
}


def git(path, *args, check=True):
    return subprocess.run(["git", "-C", str(path), *args], check=check,
                          env=dict(os.environ, GIT_LFS_SKIP_SMUDGE="1"),
                          stdout=subprocess.PIPE, stderr=None if check else subprocess.PIPE,
                          text=True, encoding="utf-8", errors="replace")


def patch_checkout(path, key):
    patches = []
    if key == "diff":
        patches.append(ROOT / "extensions/Audio/scripts/diffrhythm_inference_only.patch")
    if key not in ("ace", "h3"):
        name = MODELS[key][0].split("/")[-1]
        patches.append(PATCHES / f"{name}.patch")
    pending = [str(p) for p in patches if
               git(path, "apply", "--reverse", "--check", str(p), check=False).returncode]
    if pending:
        # Check the whole set before changing an existing checkout.
        git(path, "apply", "--check", *pending)
        git(path, "apply", *pending)


def install(key, root=SOURCES):
    repo, revision = MODELS[key]
    url = f"https://github.com/{repo}.git"
    name = repo.split("/")[-1]
    path = root / name
    root.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        # Never overwrite a user checkout or publish a partial clone.
        with tempfile.TemporaryDirectory(dir=root) as tmp:
            git(tmp, "clone", "--depth=1", "--no-checkout",
                "--config", "core.autocrlf=false", url, "src")
            src = Path(tmp) / "src"
            if git(src, "rev-parse", "HEAD").stdout.strip() != revision:
                git(src, "fetch", "--depth=1", "origin", revision)
            git(src, "checkout", "--detach", revision)
            patch_checkout(src, key)
            src.rename(path)
    else:
        if not (path / ".git").is_dir() or git(path, "rev-parse", "HEAD").stdout.strip() != revision:
            raise RuntimeError(f"{path}: expected {revision}, preserve or move the existing checkout first")
        patch_checkout(path, key)
    print(f"{key} {revision} {path}", flush=True)


def install_overlay():
    """Install inference-only extras without replacing the base CUDA wheels."""
    requirements = ROOT / "dependencies/requirements-arm64-models.txt"
    target = SOURCES / "site"
    marker = target / ".ssui-requirements"
    pins = requirements.read_text(encoding="utf8")
    if not marker.is_file() or marker.read_text(encoding="utf8") != pins:
        if target.exists():
            raise RuntimeError(f"Move outdated or unmanaged overlay first: {target}")
        uv = ROOT / ".build/arm64-tools/bin/uv.exe"
        command = ([str(uv), "pip", "install", "--python", sys.executable, "--link-mode=copy"]
                   if uv.is_file() else [sys.executable, "-m", "pip", "install"])
        with tempfile.TemporaryDirectory(dir=SOURCES) as tmp:
            site = Path(tmp) / "site"
            subprocess.run([*command, "--target", str(site), "--no-deps", "-r", str(requirements)],
                           check=True)
            (site / marker.name).write_text(pins, encoding="utf8")
            site.rename(target)
    # The ROCm torchao placeholder breaks Transformers' CUDA quantizer imports.
    shim = ROOT / "extensions/Audio/ssui_audio/heart_rocm_shim/torchtune/__init__.py"
    dest = target / "heart_cuda_shim/torchtune/__init__.py"
    dest.parent.mkdir(parents=True, exist_ok=True)
    if not dest.exists() or dest.read_bytes() != shim.read_bytes():
        dest.write_bytes(shim.read_bytes())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", choices=["all", *MODELS], nargs="?", default="all")
    parser.add_argument("--sources-only", action="store_true")
    args = parser.parse_args()
    for key in MODELS if args.model == "all" else [args.model]:
        install(key)
    if not args.sources_only and args.model in ("all", "ace", "diff", "heart", "h3"):
        install_overlay()


if __name__ == "__main__":
    main()
