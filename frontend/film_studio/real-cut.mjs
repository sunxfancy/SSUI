// Consume actual Wan job outputs, run the director in the browser and export both cuts.
import { chromium } from "@playwright/test";
import { spawn } from "node:child_process";
import { readFileSync, writeFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { setTimeout as wait } from "node:timers/promises";
import assert from "node:assert/strict";
import JSZip from "jszip";
const root = fileURLToPath(new URL("../../", import.meta.url));
const dir = root + "output/film-real/";
const report = JSON.parse(
  readFileSync(dir + (process.argv[2] || "report.json"), "utf8"),
);
const port = 25000 + Math.floor(Math.random() * 12000);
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
  const url = "http://127.0.0.1:" + port + "/film_studio/";
  for (let n = 0; n < 240; n++) {
    if (host.exitCode !== null) throw Error("Film host exited");
    if (
      await fetch(url)
        .then((r) => r.ok)
        .catch(() => false)
    )
      break;
    await wait(250);
  }
  const page = await browser.newPage({
    viewport: { width: 1520, height: 960 },
  });
  const errors = [];
  page.on("pageerror", (e) => errors.push(String(e)));
  page.on("dialog", async (d) => {
    if (d.type() === "confirm") console.log(d.message());
    await d.accept(
      d.message().includes("开场要求")
        ? "Please reorder [1, 2, 3, 4] by moving 3 to the front. Do not change the order of the remaining items."
        : "戒指 · Wan",
    );
  });
  const click = (a) => page.click('[data-action="' + a + '"]');
  // Two original synthesis tracks, no third-party audio or model output.
  async function score(name, notes, selector) {
    const rate = 48000,
      size = 6 * rate,
      wave = Buffer.alloc(44 + size * 2);
    wave.write("RIFF");
    wave.writeUInt32LE(wave.length - 8, 4);
    wave.write("WAVEfmt ", 8);
    wave.writeUInt32LE(16, 16);
    wave.writeUInt16LE(1, 20);
    wave.writeUInt16LE(1, 22);
    wave.writeUInt32LE(rate, 24);
    wave.writeUInt32LE(rate * 2, 28);
    wave.writeUInt16LE(2, 32);
    wave.writeUInt16LE(16, 34);
    wave.write("data", 36);
    wave.writeUInt32LE(size * 2, 40);
    for (let i = 0; i < size; i++) {
      const t = i / rate;
      let sample = 0;
      for (const [at, hz, decay, level] of notes) {
        if (t < at) continue;
        const s = t - at,
          phi = 2 * Math.PI * hz * s;
        sample +=
          level *
          Math.min(1, s * 40) *
          Math.exp(-s * decay) *
          (Math.sin(phi) +
            0.22 * Math.sin(2.003 * phi) +
            0.1 * Math.sin(3.01 * phi));
      }
      wave.writeInt16LE(
        Math.round(sample * Math.min(1, (6 - t) * 2)),
        44 + i * 2,
      );
    }
    const choose = page.waitForEvent("filechooser");
    await click("audio");
    await (
      await choose
    ).setFiles({ name, mimeType: "audio/wav", buffer: wave });
    await page.waitForSelector(selector);
  }
  const save = async (a, name) => {
    const result = page.waitForEvent("download", { timeout: 120000 });
    await click(a);
    await (await result).saveAs(dir + name);
  };
  await page.goto(url);
  await click("new");
  await page.waitForSelector("[data-action=release]");
  for (const [i, job] of report.slice(0, 4).entries()) {
    assert.equal(job.state, "done");
    assert.match(job.result, /^[a-f0-9]{64}$/);
    await page.click('#shots [data-clip="' + i + '"]');
    const input = page.waitForEvent("filechooser");
    await click("take");
    await (
      await input
    ).setFiles({
      name: "Wan " + (i + 1) + ".mp4",
      mimeType: "video/mp4",
      buffer: readFileSync(dir + "library/assets/" + job.result),
    });
    await click("use" + job.result);
    await page.waitForSelector("text=✓ 选用中");
  }
  await score(
    "room.wav",
    [
      [0, 110, 0.38, 2000],
      [0.32, 164.81, 0.42, 1300],
      [2, 130.81, 0.38, 1700],
      [3.95, 98, 0.6, 1900],
    ],
    "#audio0",
  );
  await score(
    "ring.wav",
    [
      [0, 880, 2, 2300],
      [0.18, 1318.51, 2.8, 820],
    ],
    "#audio1_0",
  );
  await page.fill("#audio1_0", "60");
  await page.locator("#audio1_0").blur();
  await save("final", "j-cut.mp4");
  await page.fill("#audio1_0", "72");
  await page.locator("#audio1_0").blur();
  await click("lockClip");
  await click("save");
  await page.waitForFunction(
    () => !document.querySelector("#status").textContent.includes("未保存"),
  );
  await save("final", "narrative.mp4");
  await click("opening");
  for (let n = 0; n < 180; n++) {
    await wait(1000);
    await click("jobs");
    const b = page.locator("#jobs button").first();
    if ((await b.count()) && (await b.getAttribute("data-state")) === "done") {
      await b.click();
      break;
    }
    if ((await b.count()) && (await b.getAttribute("data-state")) === "failed")
      throw Error(await b.textContent());
  }
  const pid = await page.inputValue("#library");
  const jobs = await (
    await page.request.get(new URL("/api/film/" + pid + "/jobs", url).href)
  ).json();
  writeFileSync(dir + "director-result.json", JSON.stringify(jobs, null, 2));
  console.log(jobs[0].result, await page.textContent("#notice"));
  await page.waitForFunction(
    () => document.querySelector("#variants").options.length === 3,
  );
  await click("undo");
  assert.equal(await page.locator("#variants option").count(), 2);
  await click("redo");
  await page.selectOption("#variants", "2");
  await page.fill("#audio1_0", "0");
  await page.locator("#audio1_0").blur();
  await click("save");
  await page.waitForFunction(
    () => !document.querySelector("#status").textContent.includes("未保存"),
  );
  await save("final", "suspense.mp4");
  await save("export", "film.ssfilm.zip");
  const z = await JSZip.loadAsync(readFileSync(dir + "film.ssfilm.zip"));
  const p = JSON.parse(await z.file("film.ssfilm.json").async("string"));
  assert.deepEqual(
    p.sequences[0].clips.map((c) => c.take),
    report.slice(0, 4).map((j) => j.result),
  );
  assert.deepEqual(
    p.sequences[2].clips.map((c) => c.take),
    [2, 0, 1, 3].map((i) => report[i].result),
  );
  await click("compare");
  await page.waitForSelector("dialog video");
  await page.screenshot({ path: dir + "review.png" });
  assert.deepEqual(errors, []);
  console.log("Real-model edit verified", pid);
} finally {
  host.kill();
  await browser.close();
}
