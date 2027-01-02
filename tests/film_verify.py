"""Decode both real exports and verify picture order and sound cue timing."""
import subprocess
from pathlib import Path
from zipfile import ZipFile

import imageio_ffmpeg as ff
import numpy as np


def decode(name, *args):
    return subprocess.check_output([
        ff.get_ffmpeg_exe(), "-v", "error", "-i",
        str(Path("output/film-real") / (name + ".mp4")), *args, "-"
    ])


def verify(name, cue):
    frames = np.frombuffer(decode(name, "-an", "-pix_fmt", "gray", "-f", "rawvideo"),
                           dtype=np.uint8).reshape(144, 540, 960)
    sound = np.frombuffer(decode(name, "-vn", "-ac", "1", "-ar", "48000", "-f", "s16le"),
                          dtype="<i2")
    assert abs(len(sound) - 288000) <= 1024
    # One 24 fps frame contains 2000 samples. Measure the 880 Hz ring separately from music.
    tone = np.exp(-2j * np.pi * 880 * np.arange(2000) / 48000)
    energy = abs(sound[:288000].reshape(144, 2000) @ tone)
    onset = int(np.argmax(energy > energy.max() * 0.3))
    print(name, len(frames), "frames, ring onset", onset)
    assert onset == cue
    return frames[:, ::8, ::8].astype(float)


if __name__ == "__main__":
    a = verify("narrative", 72)
    assert np.array_equal(a, verify("j-cut", 60))
    b = verify("suspense", 0)
    expected = np.concatenate([a[72:96], a[:72], a[96:]])
    error = abs(expected - b).mean(axis=(1, 2))
    print("Peak per-frame mean luma difference", error.max())
    assert error.max() < 8
    with ZipFile("output/film-real/film.ssfilm.zip") as archive:
        assert archive.testzip() is None
        print(archive.namelist())
