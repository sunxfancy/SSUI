import { chromium } from "@playwright/test";
import { spawn } from "node:child_process";
import assert from "node:assert/strict";
import { setTimeout as delay } from "node:timers/promises";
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
    p.on("pageerror", (e) => errors.push(e.message));
    p.on("dialog", (d) =>
      d.accept(d.type() === "prompt" ? d.defaultValue() || "末班车" : undefined),
    );
    await p.goto(url);
    await p.waitForSelector("#track button");
    return p;
  };

  const p=await page(),dir="../../output/film-real/cinema/";
  const choose=p.waitForEvent("filechooser");
  await p.click("[data-action=import]");
  await (await choose).setFiles(dir+"edit.ssfilm.zip");
  await p.waitForFunction(()=>document.querySelectorAll(".sound canvas[width='2048']").length===2 &&
    [...document.querySelectorAll("#track .thumb")].every(e=>e.style.backgroundImage),null,{timeout:90000});
  const save=async(a,file)=>{
    const dl=p.waitForEvent("download",{timeout:180000});
    await p.click('[data-action="'+a+'"]');
    await (await dl).saveAs(dir+file);
  };
  await save("final","last-train.mp4");
  await save("export","last-train.ssfilm.zip");
  await p.click('[data-panel="generation"]');
  await p.selectOption("#guide","cinema");
  await p.waitForSelector("#portrait:visible");
  await p.locator("#shots button").filter({hasText:"挥手"}).first().click();
  await p.waitForFunction(() => {
    const info = document.querySelector("#takeInfo");
    return !info.hidden && info.textContent.includes("actor.png") &&
      info.textContent.includes("cinema") && info.textContent.includes("姿态占比");
  });
  await p.click("[data-action=dual]");
  await p.selectOption("#proof","depth");
  await p.waitForSelector('#screen[data-guide="depth"] #proofFrame:visible');
  await p.selectOption("#proof","pose");
  await p.locator("#seek").evaluate(el=>{el.value=Number(el.value)+36; el.dispatchEvent(new Event("input"));});
  await p.waitForSelector('#screen[data-guide="pose"] #proofFrame:visible');
  await p.waitForFunction(()=>{const v=document.querySelector("#monitor");return v.readyState>=2 && !v.seeking && v.currentTime>1.4;});
  await p.screenshot({path:dir+"review.png"});
  assert.deepEqual(errors,[]);
} finally {
  host.kill();
  await browser.close();
}
