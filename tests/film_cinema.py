"""Generate a reusable original character reference with the local Wan workflow."""
import json
import os
import secrets
import shutil
import subprocess
import sys
from pathlib import Path

import imageio_ffmpeg
from fastapi import FastAPI
from fastapi.testclient import TestClient
from server.film import mount_film
from tests.film_host import real_host

OUT = Path("output/film-real/cinema")
CHARACTER = ("A young East Asian man, 28 years old, black tousled short hair, clean shaven, "
             "wearing a mustard yellow rain jacket over a navy blue crew neck sweater and dark jeans.")


def main():
    train = "--train" in sys.argv
    express = train and "--express" in sys.argv
    name = "express" if express else ("train" if train else "portrait")
    OUT.mkdir(exist_ok=True, parents=True)
    app = FastAPI(lifespan=real_host)
    mount_film(app, OUT/"library")
    with TestClient(app,headers={"X-Film-Token":os.getenv("SSUI_FILM_TOKEN","")}) as client:
        session = secrets.token_hex(20)
        pid = client.post("/api/film", json=dict(session=session, data={"format":1,"name":"Platform"})).json()["id"]
        route = f"/api/film/{pid}"
        epoch = client.post(route+"/open", json=dict(session=session)).json()["epoch"]
        prompt = ("Live action 35mm film. Medium close-up portrait from the chest up, facing camera. "
                  + CHARACTER + " He looks past the camera with a bittersweet smile on a quiet railway platform "
                  "at dusk, natural skin texture, soft amber rim light, blue hour, shallow depth of field, "
                  "out of focus station lights in the distance. Subtle breeze in his hair.")
        if train:
            prompt = ("Live action cinematic telephoto shot of the rear of a silver passenger train departing "
                      "from a railway station in Japan at blue hour. Two glowing red tail lights recede down "
                      "wet tracks, rows of golden platform lamps reflected in puddles, deep indigo sky. "
                      "Empty station. Locked off camera, realistic 35mm photography, gentle rain.")
        if express:
            prompt = ("A real documentary video shot on a railway platform. A silver Japanese commuter train "
                      "speeds past the stationary camera from left to right. Close side view of the train "
                      "windows rapidly passing in front of the lens, beautiful reflections of the orange sunset, "
                      "motion blur, natural light, pale blue sky. The last carriage leaves the frame.")
        spec = dict(session=session, epoch=epoch, key=secrets.token_hex(20),kind="wan",seed=1074 if express else 391,
                    preset="standard",prompt=prompt,snapshot={"sequence":{"clips":[{"start":0,"end":48}]},"index":0})
        client.post(route+"/jobs",json=spec).raise_for_status()
        job = client.get(route+"/jobs").json()[0]
        if job["state"] != "done":
            raise RuntimeError(job["result"])
        (OUT/f"{name}.json").write_text(json.dumps(job,indent=2))
        shutil.copyfile(OUT/"library"/"assets"/job["result"], OUT/f"{name}.mp4")
        subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(),"-loglevel","error","-y","-i",str(OUT/f"{name}.mp4"),
                        "-frames:v","1",str(OUT/(name+".png" if train else "actor.png"))],check=True)


if __name__ == "__main__":
    main()
