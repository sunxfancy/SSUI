import { chromium } from "@playwright/test";
import { spawn } from "node:child_process";
import assert from "node:assert/strict";
import { setTimeout as delay } from "node:timers/promises";
import { mkdirSync } from "node:fs";
import { fileURLToPath } from "node:url";
const root = new URL("../../", import.meta.url);
const port = 20000 + Math.floor(Math.random() * 20000);
const host = spawn(
  fileURLToPath(
    new URL(
      process.platform === "win32"
        ? ".venv/Scripts/python.exe"
        : ".venv/bin/python",
      root,
    ),
  ),
  ["-m", "tests.film_host", String(port)],
  { cwd: root, stdio: "inherit", env: { ...process.env, SSUI_FILM_TOKEN: "" } },
);
const url = "http://127.0.0.1:" + port + "/film_studio/";
const browser = await chromium.launch({
  args: ["--enable-unsafe-swiftshader"],
});
const errors = [];
try {
  for (let i = 0; i < 50; i++) {
    if (host.exitCode !== null) throw Error("test host exited");
    if (
      await fetch(url)
        .then((r) => r.ok)
        .catch(() => false)
    )
      break;
    await delay(100);
  }
  const page = async () => {
    const p = await browser.newPage({ viewport: { width: 1440, height: 900 } });
    p.setDefaultTimeout(18000);
    p.on("pageerror", (e) => { console.error(e); errors.push(e.message); });
    p.on("console", msg => {if(msg.text().includes("Shader Error")) errors.push(msg.text());});
    p.on("dialog", (d) =>
      d.accept(d.type() === "prompt" ? d.defaultValue() || "戒指" : undefined),
    );
    await p.goto(url);
    await p.waitForSelector("#track button");
    return p;
  };
  const a = await page();
  await a.click("[data-action=new]");
  await a.waitForSelector("[data-action=release]");
  if (process.argv.includes("--human")) {
    const folder="../../output/film-real/anny/";
    mkdirSync(folder,{recursive:true});
    await a.click('[data-panel="body"]');
    const set = (key,v)=>a.locator('[data-shape="'+key+'"]').fill(String(v));
    const save = async (name) => {
      await a.click('[data-panel="generation"]');
      await a.selectOption("#guide","cinema");
      const download = a.waitForEvent("download",{timeout:90000});
      await a.click('[data-action="guides"]');
      await (await download).saveAs(folder+name+".zip");
      await a.click('[data-panel="body"]');
    };
    await set("height",158);
    await set("gender",10);
    await set("weight",28);
    await a.click('[data-action="frontView"]');
    await a.screenshot({path:folder+"small.png"});
    await a.click('[data-action="free"]');
    await save("small");
    await set("height",189);
    await set("gender",98);
    await set("muscle",92);
    await set("weight",64);
    await set("torso",40);
    await set("arm",38);
    await a.click("#save");
    await a.waitForSelector("#save:disabled");
    await a.click('[data-action="frontView"]');
    await a.screenshot({path:folder+"large.png"});
    await a.click('[data-action="sideView"]');
    await a.screenshot({path:folder+"side.png"});
    await a.click('[data-action="free"]');
    await save("large");
    await a.click('#shots [data-clip="1"]');
    await a.screenshot({path:folder+"face.png"});
    assert.deepEqual(errors,[]);
  }
  const b = await page();
  await b.selectOption("#library", { index: 1 });
  await b.click("[data-action=ask]");
  await a.click("[data-action=grant]");
  await b.waitForSelector("[data-action=release]");
  if(process.argv.includes("--human")) {
    assert.equal(await b.inputValue('[data-shape="height"]'),"189");
    assert.equal(await b.inputValue('[data-shape="muscle"]'),"92");
  }
  await b.click('#shots [data-clip="2"]');
  assert.equal(await b.textContent("#tc"), "00:03:00");
  await b.selectOption("#speed", "0.5");
  await b.click("#save");
  await a.waitForFunction(() =>
    document.querySelector("#total").textContent.startsWith("168"),
  );
  mkdirSync("../../test-artifacts/film", { recursive: true });
  for (const i of [0, 1, 2]) {
    await b.click('#shots [data-clip="' + i + '"]');
    await b.screenshot({ path: "../../test-artifacts/film/shot" + i + ".png" });
  }
  assert.deepEqual(errors, []);
  const download = b.waitForEvent("download", { timeout: 120000 });
  await b.click("[data-action=render]");
  await b
    .waitForFunction(
      () => document.querySelector("#notice").textContent.startsWith("完成"),
      null,
      { timeout: 90000 },
    )
    .catch(async (err) => {
      console.error(await b.textContent("#notice"), errors);
      throw err;
    });
  await (await download).saveAs("../../test-artifacts/film/preview.mp4");
  async function upload(action, path) {
    const selection = b.waitForEvent("filechooser");
    await b.click('[data-action="' + action + '"]');
    await (await selection).setFiles(path);
  }
  await upload("take", "../../test-artifacts/film/preview.mp4");
  await b.waitForSelector("[data-action^=use]");
  const wave = Buffer.alloc(44 + 96000);
  wave.write("RIFF", 0);
  wave.writeUInt32LE(wave.length - 8, 4);
  wave.write("WAVEfmt ", 8);
  wave.writeUInt32LE(16, 16);
  wave.writeUInt16LE(1, 20);
  wave.writeUInt16LE(1, 22);
  wave.writeUInt32LE(48000, 24);
  wave.writeUInt32LE(96000, 28);
  wave.writeUInt16LE(2, 32);
  wave.writeUInt16LE(16, 34);
  wave.write("data", 36);
  wave.writeUInt32LE(96000, 40);
  for (let i = 0; i < 48000; i++)
    wave.writeInt16LE(
      Math.round(800 * Math.sin((i * 440 * Math.PI) / 24000)),
      44 + 2 * i,
    );
  await upload("audio", {
    name: "tone.wav",
    mimeType: "audio/wav",
    buffer: wave,
  });
  await b.fill("#audio0", "12");
  await b.locator("#audio0").blur();
  await upload("audio", {
    name: "ambience.wav",
    mimeType: "audio/wav",
    buffer: wave,
  });
  await b.fill("#audio1_0", "36");
  await b.locator("#audio1_0").blur();
  for (const i of [0, 1, 2, 3]) {
    await b.click('#shots [data-clip="' + i + '"]');
    await b.click("[data-action^=use]");
    await b.waitForSelector("text=✓ 选用中");
  }
  await b.click("#save");
  await b.waitForFunction(
    () => !document.querySelector("#status").textContent.includes("未保存"),
  );
  const backup = b.waitForEvent("download");
  await b.click("[data-action=export]");
  await (await backup).saveAs("../../test-artifacts/film/film.ssfilm.zip");
  await upload("import", "../../test-artifacts/film/film.ssfilm.zip");
  await b.waitForFunction(
    () => document.querySelector("#library").options.length === 3,
  );
  await b.waitForSelector("text=✓ 选用中");
  const final = b.waitForEvent("download", { timeout: 90000 });
  await b.click("[data-action=final]");
  await (await final).saveAs("../../test-artifacts/film/final.mp4");
  for (const op of [
    "sceneCopy",
    "partner",
    "reach",
    "lockRig",
    "layout",
    "check",
  ])
    await b.click("[data-action=" + op + "]");
  assert.match(await b.textContent("#contact"), /构图偏差/);
  await b.screenshot({ path: "../../test-artifacts/film/constraints.png" });
  await b.click("[data-action=monitor]");
  await b.waitForSelector("#monitor:visible");
  await b.click("[data-action=monitor]");
  await b.click("[data-action=free]");
  await b.click("[data-action=free]");
  assert.deepEqual(errors, []);
  console.log("Two sessions, transfer, save, 168 frames, 3 captures OK");
  if (process.argv.includes("--studio")) {
    const editor = await page();
    const choose = editor.waitForEvent("filechooser");
    await editor.click("[data-action=import]");
    await (
      await choose
    ).setFiles("../../output/film-real/both/controlled.ssfilm.zip");
    await editor.waitForFunction(
      () =>
        document.querySelectorAll("#track .thumb").length === 3 &&
        [...document.querySelectorAll("#track .thumb")].every(
          (e) => e.style.backgroundImage,
        ) &&
        document.querySelector(".sound canvas")?.width === 2048,
    );
    const doAction = (a) => editor.click("[data-action=" + a + "]");
    const capture = (name) =>
      editor.screenshot({ path: "../../output/film-real/" + name + ".png" });
    const drag = async (selector, dx, dy = 0) => {
      const r = await editor.locator(selector).first().boundingBox();
      await editor.mouse.move(r.x + r.width / 2, r.y + r.height / 2);
      await editor.mouse.down();
      await editor.mouse.move(r.x + r.width / 2 + dx, r.y + r.height / 2 + dy, {
        steps: 6,
      });
      await editor.mouse.up();
    };
    await drag(".left .resize", 32);
    await drag(".cut", 43);
    assert.equal(await editor.inputValue("#cut0"), "51");
    await doAction("undo");
    await drag(".sound canvas", 43);
    assert.equal(await editor.inputValue("#audio0"), "3");
    await doAction("undo");
    await editor.click('[data-panel="generation"]');
    await editor.selectOption("#guide", "both");
    await editor.fill("#seed", "145");
    await editor.locator("#ruler").click({ position: { x: 590, y: 12 } });
    await doAction("dual");
    await editor.waitForFunction(
      () =>
        document.querySelector("#monitor").readyState >= 2 &&
        !document.querySelector("#monitor").seeking,
    );
    await capture("dual");
    for (const channel of ["pose", "depth", "rgb"]) {
      await editor.selectOption("#proof", channel);
      await editor.waitForSelector(
        '#screen[data-guide="' + channel + '"] #proofFrame:visible',
      );
      await capture(channel);
    }
    await doAction("dual");
    await doAction("monitor");
    await editor.click('[data-panel="inspector"]');
    await editor.setViewportSize({ width: 1600, height: 980 });
    await delay(400);
    await capture("workspace");
    await editor.setViewportSize({ width: 1000, height: 700 });
    await delay(200);
    await capture("compact");
    assert.deepEqual(errors, []);
  }
} finally {
  host.kill();
  await browser.close();
}
