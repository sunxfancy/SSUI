"""Prepare the nonlinear edit from actual Film jobs, then render in Film Studio."""
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import wave
from zipfile import ZipFile, ZIP_DEFLATED

import imageio_ffmpeg as ff
import numpy as np
from scipy import signal

OUT = Path("output/film-real/cinema")
RATE = 48000


def score(seconds):
    """Original quiet piano cue plus a train passing, synced to the picture cut."""
    t = np.arange(round(seconds*RATE))/RATE
    music = np.zeros_like(t)
    for at,note,volume in [(0,50,.055),(.18,57,.043),(.61,64,.032),(1.3,69,.026),
                           (2.1,54,.044),(2.39,61,.033),(3.17,66,.023),
                           (4,43,.05),(4.18,50,.034),(4.8,59,.026),(5.35,62,.023),
                           (6.4,45,.044),(6.83,57,.023),(7.1,64,.027),
                           (8.03,38,.061),(8.15,50,.05),(8.32,57,.024),(8.6,64,.028)]:
        s = np.maximum(0, t-at)
        hz = 440*2**((note-69)/12)
        for k,level in [(1,1),(2,.32),(3,.16),(4,.06)]:
            music += volume*level*np.sin(2*np.pi*hz*k*(1+.0004*k)*s)*(
                1-np.exp(-180*s))*np.exp(-s*(.72+.28*k))
    rng = np.random.default_rng(391)
    def noise(low, high):
        raw = signal.sosfilt(signal.butter(3,[low,high],fs=RATE,btype="bandpass",output="sos"),
                             rng.standard_normal(len(t)))
        return raw/raw.std()
    wind = .002*noise(300,3500)+.003*noise(70,130)
    rush = np.exp(-((t-(seconds-2.25))/1.43)**2)
    train = rush*(.024*noise(45,180)+.008*noise(400,1700)+.013*np.sin(2*np.pi*(142*t-1.5*t*t)))
    train += rush*.022*noise(60,400)*np.exp(-((t%.43)/.04)**2)
    return (music+wind+train)*np.clip(t/.15,0,1)*np.clip((seconds-t)/1.2,0,1)


def wav(samples):
    out = io.BytesIO()
    with wave.open(out,"wb") as file:
        file.setparams((1,2,RATE,0,"NONE",""))
        file.writeframes((np.clip(samples,-1,1)*32767).astype("<i2").tobytes())
    return out.getvalue()


def assemble(names):
    assets, blobs, scenes, clips = {}, {}, {}, []
    project = None
    def add(data, info):
        key=hashlib.sha256(data).hexdigest()
        assets[key]=info
        blobs[key]=data
        return key
    for name in names:
        if name in ("portrait","train","express"):
            job=json.loads((OUT/f"{name}.json").read_text())
            title="回望" if name=="portrait" else "列车远去"
            key=add((OUT/f"{name}.mp4").read_bytes(),dict(name=title,kind="video",job=job))
            assert key==job["result"]
            clips.append(dict(title=title,camera=1 if name=="portrait" else 0,
                              start=0,end=48,origin=0,speed=1,take=key))
            continue
        with ZipFile(OUT/f"{name}.ssfilm.zip") as archive:
            data=json.loads(archive.read("film.ssfilm.json"))
            if not project:
                project=data
            assert project["actorRef"]==data["actorRef"]
            clip=data["sequences"][0]["clips"][0]
            clips.append(clip)
            scenes.update(data["scenes"])
            for key,info in data["assets"].items():
                assert key==add(archive.read(key),info)
            job=assets[clip["take"]]["job"]
            guide=job["guidance"]
            assert guide["reference"]==project["actorRef"] and guide["redraw"]==1
            with ZipFile(io.BytesIO(blobs[guide["asset"]])) as z:
                assert "rgb/0.png" not in z.namelist()
                assert all(f"{channel}/{i}.png" in z.namelist() for channel in ("pose","depth") for i in range(17))
    n=sum(c["end"]-c["start"] for c in clips)
    clips[-1]["locked"]=True
    clips[-1]["fade"]=5
    bed=add(wav(score(n/24)),dict(name="末班车 · 站台与钢琴",kind="audio"))
    voice=add((OUT.parent/"zero_shot.wav").read_bytes(),dict(name="旁白 · 告别",kind="audio"))
    cue=max(0,min(48*names.index(next(x for x in names if x.startswith("wave")))-8,n-90))
    sequence=dict(name="末班车",clips=clips,audio=dict(key=bed,offset=0,gain=.75),
                  layers=[dict(key=voice,offset=cue,gain=1)])
    project.update(name="末班车",script="\n".join(c["title"]+"|2" for c in clips),
                   sequences=[sequence],assets=assets,scenes=scenes)
    with ZipFile(OUT/"edit.ssfilm.zip","w",ZIP_DEFLATED) as archive:
        archive.writestr("film.ssfilm.json",json.dumps(project,ensure_ascii=False))
        for key,data in blobs.items():
            archive.writestr(key,data)
    return n


def review_guides(names):
    """Align each 8 fps guide pair with its native generated frame, before retiming."""
    ffmpeg = ff.get_ffmpeg_exe()
    def encode():
        for name in names:
            if name in ("portrait", "train", "express"):
                continue
            with ZipFile(OUT/f"{name}.zip") as archive:
                # Use the first 16 frames just like the 48-frame timeline cut.
                inputs = b"".join(archive.read(f"{channel}/{i}.png")
                                  for i in range(16) for channel in ("pose","depth"))
            yield subprocess.check_output([
                ffmpeg, "-v","error", "-framerate","16", "-f","image2pipe","-c:v","png","-i","-",
                "-i",str(OUT/f"{name}.mp4"), "-filter_complex",
                "[0:v]scale=512:288,tile=2x1,format=yuv420p[g];"
                "[1:v]scale=512:288,fps=8[v];[g][v]hstack=shortest=1",
                "-frames:v","16","-f","rawvideo","-pix_fmt","yuv420p","-"
            ],input=inputs)
    data=b"".join(encode())
    assert len(data)==sum(x not in ("portrait","train","express") for x in names)*16*1536*288*3//2
    subprocess.run([ffmpeg,"-v","error","-y","-f","rawvideo","-pix_fmt","yuv420p",
                    "-s","1536x288","-r","8","-i","-","-c:v","libx264","-crf","15",
                    str(OUT/"guides.mp4")],input=data,check=True)


if __name__=="__main__":
    names=sys.argv[1:] or ["pan","portrait","wave-wide","express","close-natural"]
    n=assemble(names)
    review_guides(names)
    subprocess.run(["yarn.cmd" if os.name=="nt" else "yarn","workspace","ssui-film-studio","finish"],check=True)
    with ZipFile(OUT/"edit.ssfilm.zip") as source, ZipFile(OUT/"last-train.ssfilm.zip") as saved:
        edit=json.loads(source.read("film.ssfilm.json"))
        result=json.loads(saved.read("film.ssfilm.json"))
        assert result["actorRef"]==edit["actorRef"]
        assert result["assets"]==edit["assets"]
        for key in edit["assets"]:
            assert hashlib.sha256(saved.read(key)).hexdigest()==key
        sequence=result["sequences"][0]
        assert sequence["layers"]==edit["sequences"][0]["layers"]
        assert [c["take"] for c in sequence["clips"]]==[c["take"] for c in edit["sequences"][0]["clips"]]
    path=OUT/"last-train.mp4"
    count,seconds=ff.count_frames_and_secs(str(path))
    assert count==n and abs(seconds-n/24)<.02
    subprocess.run([ff.get_ffmpeg_exe(),"-v","error","-y","-i",str(path),"-vf",
                    rf"select=eq(mod(n\,48)\,32),scale=320:180,tile={len(names)}x1",
                    "-frames:v","1",str(OUT/"cuts.png")],check=True)
    raw=subprocess.check_output([ff.get_ffmpeg_exe(),"-v","error","-i",str(path),"-vn","-ac","1","-ar","48000","-f","s16le","-"])
    assert abs(len(raw)//2-2000*n)<1024 and np.frombuffer(raw,"<i2").std()>100
    print("Verified",names,count,seconds,hashlib.sha256(path.read_bytes()).hexdigest())
