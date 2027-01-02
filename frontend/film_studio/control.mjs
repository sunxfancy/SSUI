import { chromium } from "@playwright/test";
import { spawn } from "node:child_process";
import { mkdirSync, writeFileSync, readFileSync, existsSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { setTimeout as wait } from "node:timers/promises";
import assert from "node:assert/strict";
import JSZip from "jszip";
import { sample, validate } from "../../packages/film-engine/index.js";

const mode = process.argv[2] || "both";
const root = fileURLToPath(new URL("../../", import.meta.url));
const dir = root + "output/film-real/" + mode + "/";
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
  const prompt =
    "Full body cinematic shot of a man in a teal shirt and black pants, standing in a quiet sunlit apartment beside a wooden table, realistic photography, daylight.";
  page.on("dialog", (d) =>
    d.accept(
      d.message().includes("开场要求") ? "Move shot 2 to the front." : prompt,
    ),
  );
  const click = (a) => page.click('[data-action="' + a + '"]');
  const p = sample("运镜 · 动作与景深");
  p.scenes = {};
  const count = mode === "previs" ? 1 : 3;
  const shots = ["静止", "举手", "横摇"];
  const clips = shots.slice(0, count).map((title, i) => {
    const scene = sample();
    delete scene.sequences;
    const rig = [-0.7, 1.15, 3.65, -0.7, 1, 0, 35];
    scene.rigs[0] = rig;
    scene.poses = [
      { frame: 48, x: -0.7, head: 0, arm: 0 },
      { frame: 69, x: -0.7, head: 0, arm: i === 1 ? 2.95 : 0 },
    ];
    const end = [...rig];
    if (i === 2) end[3] += 0.85;
    scene.cameraKeys = {
      0: [
        { frame: 48, rig },
        { frame: 69, rig: end },
      ],
    };
    p.scenes[title] = scene;
    return { title, camera: 0, start: 48, end: 72, speed: 1, scene: title };
  });
  p.sequences = [{ name: "机位测试", clips }];
  validate(p);
  const created = await page.request.post(url + "/api/film", {
    data: { session: "x".repeat(40), data: p },
  });
  const pid = (await created.json()).id;
  await page.goto(url + "/film_studio/");
  await page.selectOption("#library", pid);
  await page.waitForSelector("[data-action=release]");
  await page.selectOption("#guide", mode);
  await page.fill("#seed", "145");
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
    for (let k = 0; k < 420; k++) {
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
  for (let i = 0; i < count; i++) {
    await page.click('#shots [data-clip="' + i + '"]');
    const job = await run("wan");
    for (const [id, ext] of [
      [job.result, "mp4"],
      [job.guidance.asset, "zip"],
    ]) {
      const r = await page.request.get(url + "/api/film/media/" + id);
      assert.ok(r.ok());
      writeFileSync(dir + i + "." + ext, await r.body());
    }
    await click("use" + job.result);
    await page.waitForFunction(
      (key) =>
        document
          .querySelector('[data-action="use' + key + '"]')
          ?.textContent.includes("选用中"),
      job.result,
    );
    if (i === 2) {
      await page.selectOption("#speed", "0.5");
      await click("lockClip");
    }
    await click("save");
    await page.waitForFunction(
      () => !document.querySelector("#status").textContent.includes("未保存"),
    );
  }
  async function save(a, file) {
    const download = page.waitForEvent("download", { timeout: 90000 });
    await click(a);
    await (await download).saveAs(dir + file);
  }
  const voice = root + "output/film-real/zero_shot.wav";
  const withVoice = count === 3 && existsSync(voice);
  if (withVoice) {
    const input = page.waitForEvent("filechooser");
    await click("audio");
    await (await input).setFiles(voice);
    await page.waitForSelector("#audio0");
    await click("save");
    await page.waitForFunction(
      () => !document.querySelector("#status").textContent.includes("未保存"),
    );
  }
  await save("final", "manual.mp4");
  await save("export", "manual.ssfilm.zip");
  writeFileSync(dir + "jobs.json", JSON.stringify(await jobs(), null, 2));
  if (count === 3) {
    await run("opening");
    await page.waitForFunction(
      () => document.querySelector("#variants").options.length === 2,
    );
    await page.selectOption("#variants", "1");
    await save("final", "director.mp4");
  }
  await save("export", "controlled.ssfilm.zip");
  writeFileSync(dir + "jobs.json", JSON.stringify(await jobs(), null, 2));
  const zip = await JSZip.loadAsync(
    readFileSync(dir + "controlled.ssfilm.zip"),
  );
  const data = JSON.parse(await zip.file("film.ssfilm.json").async("string"));
  assert.equal(Object.keys(data.assets).length, count * 2 + Number(withVoice));
  if (count === 3)
    assert.deepEqual(
      data.sequences[1].clips.map((c) => c.title),
      ["举手", "静止", "横摇"],
    );
  await page.screenshot({ path: dir + "studio.png" });
  console.log("Verified", mode);
} finally {
  host.kill();
  await browser.close();
}
