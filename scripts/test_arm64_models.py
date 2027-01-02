"""Offline real-weight smoke tests for the six managed CUDA sources."""
import argparse
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
SOURCES = ROOT / ".build/arm64-sources"


def validate_video(path):
    import av
    import numpy as np

    with av.open(str(path)) as container:
        frames = [frame.to_ndarray(format="rgb24") for frame in container.decode(video=0)]
    with av.open(str(path)) as container:
        audio = np.concatenate([frame.to_ndarray().ravel() for frame in container.decode(audio=0)])
    if len(frames) != 22 or np.array_equal(frames[0], frames[-1]):
        raise ValueError("Expected 22 frames with motion")
    if not np.isfinite(audio).all() or audio.std() <= 1e-5:
        raise ValueError("Invalid or silent audio")
    print(len(frames), frames[0].shape, "audio std", float(audio.std()))


def run(key, data, output):
    env = dict(os.environ, HF_HUB_OFFLINE="1", PYTHONUTF8="1", SSUI_RUN_MODEL_TESTS="1",
               SSUI_REMAINING_ROOT=str(data), SSUI_SONG_OUTPUT=str(output))
    site = SOURCES / "site"
    if key != "parts" and not (site / ".ssui-requirements").is_file():
        raise RuntimeError("Run yarn install:native before the full CUDA regression")
    command = [sys.executable, "tests/run_tests.py", "--test"]
    if key == "parts":
        env.update(SSUI_P3SAM_POINT_NUM="16384", SSUI_P3SAM_PROMPT_NUM="32",
                   SSUI_P3SAM_PROMPT_BATCH="8", SSUI_3D_OUTPUT=str(output))
        env.setdefault("SSUI_SEGMENT_SAMPLE", str(ROOT / ".build/dev-results/trellis/sample.glb"))
        command.append("tests.model.part_inference_test")
    elif key == "h3":
        env["PYTHONPATH"] = env["SSUI_H3_DEPS"] + os.pathsep + env.get("PYTHONPATH", "")
        command = [sys.executable, "extensions/Video/ssui_video/h3_nf4_runner.py",
                   "--model-root", str(data / "h3"), "--diffsynth-root", env["SSUI_H3_DIFFSYNTH_ROOT"],
                   "--task", "t2va", "--prompt", "A wave washes over the sand, gentle ocean sounds.",
                   "--num-frames", "22", "--num-inference-steps", "4", "--output", str(output / "h3.mp4")]
    else:
        env["ACESTEP_CHECKPOINTS_DIR"] = str(data / "ace")
        command.append(f"tests.model.song_inference_test.SongInference.test_{key}")
    log = output / f"{key}.log"
    with log.open("w", encoding="utf8") as stream:
        result = subprocess.run(command, cwd=ROOT, env=env, stdout=stream, stderr=subprocess.STDOUT)
    content = log.read_text(encoding="utf8", errors="replace")
    if result.returncode or (key != "h3" and ("Ran 1 test" not in content or "skipped=" in content)):
        raise RuntimeError(f"Failed or skipped, see {log}")
    if key == "h3":
        sys.path.insert(0, env["SSUI_H3_DEPS"])
        validate_video(output / "h3.mp4")


def main():
    keys = ("parts", "h3", "diff", "heart", "ace")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", nargs="?", default="all", choices=("all", *keys))
    parser.add_argument("--data", type=Path, default=ROOT / ".build/remaining")
    args = parser.parse_args()
    output = Path(tempfile.mkdtemp(prefix="cuda-results-", dir=ROOT / ".build"))
    print(output, flush=True)
    failed = []
    for key in keys if args.model == "all" else [args.model]:
        try:
            run(key, args.data.resolve(), output)
            print(key, "OK", flush=True)
        except Exception as error:
            print(key, error, flush=True)
            failed.append(key)
    return int(bool(failed))


if __name__ == "__main__":
    sys.exit(main())
