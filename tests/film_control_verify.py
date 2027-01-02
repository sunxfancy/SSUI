"""Check the actual projected guides, deliveries, media identity and timing."""
from pathlib import Path
import hashlib
import json
import subprocess
import sys
import zipfile

import imageio_ffmpeg as ff
import numpy as np


def measure_motion(folder, arm, pan):
    """Colour proxies for this specific teal puppet test, not a general pose detector."""
    import cv2

    def frames(i):
        cap = cv2.VideoCapture(str(folder/f"{i}.mp4"))
        try:
            for _ in range(8):
                ok, image = cap.read()
                assert ok and image.shape == (224,384,3)
                yield cv2.split(image.astype(float))
        finally:
            cap.release()

    # Follow the largest teal shirt patch against the neutral wall.
    def shirt(i):
        x = []
        for b,g,r in frames(i):
            mask = ((g-r > 30) & (b-r > 30) & (g > 45)).astype("uint8")
            _,_,stats,centres = cv2.connectedComponentsWithStats(mask)
            x.append(centres[1+stats[1:,4].argmax(),0])
        return np.array(x)

    # This crop excludes the face and table. Measure the warm-coloured hand region.
    hand = []
    for b,g,r in frames(1):
        warm = (r-g > 18) & (r-b > 16) & (r > 80)
        y,_ = np.where(warm[:150,216:256])
        hand.append(np.median(y) if len(y) >= 10 else np.nan)
    static, moving = shirt(0), shirt(2)
    target_y = [s["actors"][0][7]["uv"][1] for s in arm[:8]]
    target_x = [s["actors"][0][1]["uv"][0] for s in pan[:8]]
    valid = np.isfinite(hand)
    assert valid.sum() >= 6 and valid[0] and valid[-1]
    corr_y = np.corrcoef(np.array(hand)[valid], np.array(target_y)[valid])[0,1]
    corr_x = np.corrcoef(moving,target_x)[0,1]
    metrics = dict(hand_region_up_px=hand[0]-hand[-1],shirt_left_px=moving[0]-moving[-1],
                   static_horizontal_range_px=np.ptp(static),hand_correlation=corr_y,
                   pan_correlation=corr_x)
    print("384x224 video colour proxies",metrics)
    assert corr_x > .85 and corr_y > .85
    assert hand[0]-hand[-1] > 60 and moving[0]-moving[-1] > 50 and np.ptp(static) < 15
    return metrics


def decode(path, audio=False):
    opts = (["-vn", "-ar", "24000", "-ac", "1", "-f", "s16le"] if audio else
            ["-an", "-vf", "scale=384:216", "-pix_fmt", "gray", "-f", "rawvideo"])
    raw = subprocess.check_output([ff.get_ffmpeg_exe(), "-v", "error", "-i", str(path), *opts, "-"])
    if audio:
        return np.frombuffer(raw, "<i2").astype(float)
    return np.frombuffer(raw, "u1").reshape(-1, 216, 384).astype(float)


def verify(folder):
    report = {}
    samples, videos = [], []
    for i in range(3):
        with zipfile.ZipFile(folder/f"{i}.zip") as guide:
            assert guide.testzip() is None
            seq = json.loads(guide.read("camera.json"))["samples"]
            assert [f["frame"] for f in seq] == [48,51,54,57,60,63,66,69,71]
            samples.append(seq)
            for channel in ("depth", "pose"):
                if folder.name not in (channel, "both"):
                    continue
                assert (guide.read(f"{channel}/0.png") == guide.read(f"{channel}/7.png")) == (i == 0)
        frames = decode(folder/f"{i}.mp4")
        assert len(frames) == 9
        videos.append(frames)
    static, arm, pan = samples
    assert static[0] == arm[0] == pan[0]
    assert all(a["world"] == b["world"] for a,b in zip(static,arm))
    assert all(a["actors"][0][7]["xyz"] == b["actors"][0][7]["xyz"] for a,b in zip(static,pan))
    report["wrist_up_pixels_540p"] = arm[0]["actors"][0][7]["uv"][1] - arm[7]["actors"][0][7]["uv"][1]
    report["neck_left_pixels_540p"] = pan[0]["actors"][0][1]["uv"][0] - pan[7]["actors"][0][1]["uv"][0]
    assert report["wrist_up_pixels_540p"] > 100 and report["neck_left_pixels_540p"] > 100
    if folder.name == "both":
        report["output_motion_384x224"] = measure_motion(folder,arm,pan)
    report["generated_frame_change_mae"] = [float(abs(v[7]-v[0]).mean()) for v in videos]
    assert not np.array_equal(videos[0],videos[1]) and not np.array_equal(videos[0],videos[2])
    jobs = json.loads((folder/"jobs.json").read_text("utf8"))
    shots = [j for j in jobs if j["kind"]=="wan"]
    assert len({j["prompt"] for j in shots}) == len({j["seed"] for j in shots}) == 1
    with zipfile.ZipFile(folder/"controlled.ssfilm.zip") as z:
        assert z.testzip() is None
        data = json.loads(z.read("film.ssfilm.json"))
        for key in data["assets"]:
            assert hashlib.sha256(z.read(key)).hexdigest() == key
        original, edited = data["sequences"]
        assert [c["take"] for c in edited["clips"]] == [original["clips"][i]["take"] for i in [1,0,2]]
        assert edited["clips"][2]["locked"]
    a, b = [decode(folder/f"{name}.mp4") for name in ("manual","director")]
    assert len(a)==len(b)==96
    delta = abs(np.concatenate([a[24:48],a[:24],a[48:]])-b).mean(axis=(1,2))
    report["edit_peak_frame_mae"] = float(delta.max())
    assert delta.max() < 10
    if original.get("audio"):
        voice = decode(folder/"director.mp4",True)
        assert abs(len(voice)-96000)<1024 and voice.std()>100
        report["voice_rms"] = float(voice.std())
    print(report)
    (folder/"verification.json").write_text(json.dumps(report,indent=2))


if __name__ == "__main__":
    verify(Path("output/film-real")/(sys.argv[1] if len(sys.argv)>1 else "both"))
