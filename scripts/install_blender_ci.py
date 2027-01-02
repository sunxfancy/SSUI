"""Install the verified Blender binary used by the real camera-solve CI test."""

import hashlib
import os
import platform
import shutil
import subprocess
import sys
import tarfile
import zipfile
from pathlib import Path


VERSION = "4.5.3" if (sys.platform, platform.machine().lower()) == ("darwin", "x86_64") else "5.2.3"
SERIES = VERSION.rsplit(".", 1)[0]
BASE_URL = "https://download.blender.org/release/Blender" + SERIES
ARCHIVES = {
    ("darwin", "x86_64"): (
        "blender-4.5.3-macos-x64.dmg",
        "c1fd8f30eef1b37918659ad65c504d30cebd3e5bac74dd54f7df1a311aeebe18",
    ),
    ("win32", "arm64"): (
        "blender-5.2.3-windows-arm64.zip",
        "a539e484b1200e4a2e463560eb1672b60de846850af0e867b52a08607b910698",
    ),
    ("linux", "x86_64"): (
        "blender-5.2.3-linux-x64.tar.xz",
        "78486c018b4443efe5e75ab54c290ed8c15abafd249b862c2c9ce2530a918eec",
    ),
    ("darwin", "arm64"): (
        "blender-5.2.3-macos-arm64.dmg",
        "acc05374485a272342d4b323c15ac01953e7f697da2f1bad8af9c3bf087267a4",
    ),
    ("win32", "amd64"): (
        "blender-5.2.3-windows-x64.zip",
        "723f08a4401502561eb763cdeacf8745b31e5f3f154d287d3830d97cf75dc2fb",
    ),
}


def download_verified(archive: Path, expected_hash: str) -> None:
    sources = (
        BASE_URL,
        "https://mirrors.ocf.berkeley.edu/blender/release/Blender" + SERIES,
        "https://mirror.clarkson.edu/blender/release/Blender" + SERIES,
    )
    for index, source_url in enumerate(sources):
        try:
            subprocess.run(
                ["curl", "--fail", "--location", "--retry", "3", "--connect-timeout", "20",
                 "--output", str(archive), f"{source_url}/{archive.name}"],
                check=True,
            )
            break
        except subprocess.CalledProcessError:
            if index == len(sources) - 1:
                raise
            print(f"Download failed from {source_url}, trying another mirror", flush=True)

    digest = hashlib.sha256()
    with archive.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    if digest.hexdigest() != expected_hash:
        raise ValueError(f"Blender archive SHA-256 mismatch: {archive.name}")

def main() -> None:
    system = sys.platform
    machine = platform.machine().lower()
    filename, expected_hash = ARCHIVES[(system, machine)]
    temp = Path(os.environ["RUNNER_TEMP"]).resolve()
    archive = temp / filename
    install = temp / f"ssui-blender-{VERSION}"
    install.mkdir(exist_ok=True)
    download_verified(archive, expected_hash)

    if system == "linux":
        with tarfile.open(archive, "r:xz") as bundle:
            bundle.extractall(install, filter="data")
        executable = install / f"blender-{VERSION}-linux-x64" / "blender"
    elif system == "win32":
        with zipfile.ZipFile(archive) as bundle:
            bundle.extractall(install)
        executable = install / archive.stem / "blender.exe"
    else:
        mount = temp / "ssui-blender-mount"
        mount.mkdir(exist_ok=True)
        subprocess.run(["hdiutil", "attach", str(archive), "-nobrowse", "-mountpoint", str(mount)], check=True)
        try:
            app = install / "Blender.app"
            shutil.copytree(mount / "Blender.app", app)
        finally:
            subprocess.run(["hdiutil", "detach", str(mount)], check=True)
        executable = app / "Contents" / "MacOS" / "Blender"

    if not executable.is_file():
        raise FileNotFoundError(f"Blender executable missing after extraction: {executable}")
    subprocess.run([str(executable), "--background", "--factory-startup", "--python-expr",
                    f"import bpy; assert bpy.app.version_string.startswith('{VERSION}')"], check=True)
    with Path(os.environ["GITHUB_ENV"]).open("a", encoding="utf-8") as github_env:
        github_env.write(f"BLENDER_EXECUTABLE={executable}\n")
    print(f"Verified Blender {VERSION}: {executable}")


if __name__ == "__main__":
    main()
