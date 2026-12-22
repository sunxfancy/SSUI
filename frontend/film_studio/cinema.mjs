import { chromium } from "@playwright/test";
import { spawn } from "node:child_process";
import { mkdirSync, writeFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { setTimeout as wait } from "node:timers/promises";
import assert from "node:assert/strict";
import { sample, validate } from "../../packages/film-engine/index.js";

const root = fileURLToPath(new URL("../../", import.meta.url));
const dir = root + "output/film-real/cinema/";
mkdirSync(dir, { recursive: true });
const port = 25000 + Math.floor(Math.random() * 12000);
const url = "http://127.0.0.1:" + port;
const host = spawn(
  root +
    (process.platform === "win32"
      ? ".venv/Scripts/python.exe"
      : ".venv/bin/python"),
  ["-m", "tests.film_host", String(port), "--real"],
  { cwd: root, stdio: "inherit", env: { ...process.env, SSUI_FILM_TOKEN: "" } },
);
const browser = await chromium.launch({
  args: ["--enable-unsafe-swiftshader"],
});
try {
  for (let n = 0; n < 240; n++) {
    if (host.exitCode !== null) throw Error("Host failed");
    if (
      await fetch(url + "/film_studio/")
        .then((r) => r.ok)
        .catch(() => false)
    )
      break;
    await wait(250);
  }
  const page = await browser.newPage({
    viewport: { width: 1550, height: 960 },
  });
  page.on("pageerror", console.error);

  const actor =
    "Photorealistic live-action footage of the same young Chinese man with short tousled black hair, clean shaven, wearing a mustard yellow rain jacket over a dark navy turtleneck.";
  const style =
    "Shot on location on a railway platform at sunset, natural skin texture and facial detail, soft diffused daylight, shallow depth of field, realistic cinematography.";
  const scenes = {
    wave: {
      title: "挥手",
      rig: [-0.8, 1.48, 3.18, -0.65, 1.54, 0, 38],
      prompt:
        "Medium shot. Facing the camera with a gentle smile, he raises his left hand to wave goodbye, palm open. His other arm remains down. Still camera.",
    },
    pan: {
      title: "等候",
      rig: [-0.8, 1.25, 3.95, -1.45, 1, 0, 35],
      pan: 1.35,
      prompt:
        "Wide full body view, camera pans to the right past a man standing on the station platform. The man moves from right to left across the frame. He waits with both arms down.",
    },
    close: {
      title: "目送",
      rig: [-0.8, 1.6, 1.45, -0.8, 1.53, 0, 45],
      push: 0.35,
      prompt:
        "Slow cinematic dolly in to a closeup of his face. His eyes follow the train. He slowly lowers his head and looks down, with a quiet sad smile.",
    },
  };
  const names = process.argv.slice(2);
  if (!names.length) names.push("wave", "pan", "close");
  let prompt;
  page.on("dialog", (d) => d.accept(prompt));
  const click = (a) => page.click('[data-action="' + a + '"]');
  const p = sample("末班车");
  p.scenes = {};
  const clips = names.map((name) => {
    const { title, rig, pan, push } = scenes[name];
    const scene = sample();
    delete scene.sequences;
    scene.rigs[0] = rig;
    const end = [...rig];
    if (pan) end[3] += pan;
    if (push) end[2] -= push;
    scene.cameraKeys = {
      0: [
        { frame: 48, rig },
        { frame: 93, rig: end },
      ],
    };
    scene.poses = [48, 93].map((frame) => ({
      frame,
      x: -0.8,
      head: name === "close" && frame === 93 ? 0.55 : 0,
      arm: 0,
    }));
    if (name === "wave") {
      const down = [0, -1, 0];
      const direction = (a) => [Math.sin(a), -Math.cos(a), 0];
      scene.motionLayers = [
        {
          start: 48,
          name: "告别",
          region: "upper",
          weight: 1,
          frames: Array.from({ length: 48 }, (_, i) => {
            const t = Math.min(1, Math.max(0, (i - 3) / 32));
            const swing = 2.04 * t * t * (3 - 2 * t);
            return {
              head: [0, 1, 0],
              LeftArm: down,
              LeftForeArm: down,
              RightArm: direction(swing),
              RightForeArm: direction(swing + Math.min(1, 2 * t) * 0.86),
            };
          }),
        },
      ];
    }
    p.scenes[name] = scene;
    return { title, camera: 0, start: 48, end: 96, speed: 1, scene: name };
  });
  p.sequences = [{ name: "末班车", clips }];
  validate(p);
  const created = await page.request.post(url + "/api/film", {
    data: { session: "x".repeat(40), data: p },
  });
  const pid = (await created.json()).id;
  await page.goto(url + "/film_studio/");
  await page.selectOption("#library", pid);
  await page.waitForSelector("[data-action=release]");
  await page.click('[data-panel="generation"]');
  await page.selectOption("#guide", "cinema");
  const chooser = page.waitForEvent("filechooser");
  await click("actorRef");
  await (await chooser).setFiles(dir + "actor.png");
  await page.waitForSelector("#portrait:visible");
  await page.fill("#character", actor);
  await page.locator("#character").blur();
  await page.selectOption("#quality", process.env.FILM_QUALITY || "standard");
  await page.fill("#seed", process.env.FILM_SEED || "391");
  await page.fill("#strength", process.env.FILM_SCALE || "0.95");
  await page.fill("#balance", process.env.FILM_POSE || "0.9");
  const jobs = async () =>
    (await page.request.get(url + "/api/film/" + pid + "/jobs")).json();
  async function run(action) {
    const n = (await jobs()).length;
    const response = page.waitForResponse(
      (r) => r.url().endsWith("/jobs") && r.request().method() === "POST",
      { timeout: 45000 },
    );
    await click(action);
    const r = await response;
    if (!r.ok()) throw Error(await r.text());
    for (let k = 0; k < 1800; k++) {
      await wait(1000);
      const list = await jobs();
      if (list.length <= n || list[0].state === "running") continue;
      const job = list[0];
      console.log(action, job.state, job.result);
      assert.equal(job.state, "done");
      await click("jobs");
      const b = page.locator("#jobs button").first();
      await page.waitForFunction(
        (key) =>
          document.querySelector("#jobs button")?.dataset.key === key &&
          document.querySelector("#jobs button")?.dataset.state === "done",
        job.key,
      );
      await b.click();
      return job;
    }
    throw Error("Task timed out");
  }

  for (const [i, name] of names.entries()) {
    const prefix = dir + name + (process.env.FILM_SUFFIX || "");
    await page.click('#shots [data-clip="' + i + '"]');
    prompt = scenes[name].prompt + " " + style;
    const job = await run("wan");
    assert.ok(job.guidance.reference);
    writeFileSync(prefix + ".json", JSON.stringify(job, null, 2));
    for (const [id, ext] of [
      [job.result, "mp4"],
      [job.guidance.asset, "zip"],
    ]) {
      const r = await page.request.get(url + "/api/film/media/" + id);
      assert.ok(r.ok());
      writeFileSync(prefix + "." + ext, await r.body());
    }
    await click("use" + job.result);
    await page.waitForFunction(
      (key) =>
        document
          .querySelector('[data-action="use' + key + '"]')
          ?.textContent.includes("选用中"),
      job.result,
    );
    await click("save");
  }
  const result = page.waitForEvent("download");
  await click("export");
  await (
    await result
  ).saveAs(
    dir + names.join("-") + (process.env.FILM_SUFFIX || "") + ".ssfilm.zip",
  );
} finally {
  host.kill();
  await browser.close();
}
