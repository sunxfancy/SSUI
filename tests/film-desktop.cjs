// Only launch the isolated QA installation. Never alter the user's production settings.
const { chromium } = require("@playwright/test");
const { spawn } = require("node:child_process");
const { setTimeout: delay } = require("node:timers/promises");
const { join, resolve } = require("node:path");
const fs = require("node:fs");
const assert = require("node:assert/strict");
const net = require("node:net");

async function freePort() {
  const s = net.createServer();
  await new Promise((ok) => s.listen(0, "127.0.0.1", ok));
  const port = s.address().port;
  await new Promise((ok) => s.close(ok));
  return port;
}

async function test() {
  const port = await freePort(),
    debug = await freePort();
  const settings = join(
    process.env.APPDATA,
    "com.ssui.film.qa",
    "settings.json",
  );
  const exe = resolve("build/film-qa/ssui.exe");
  assert.ok(
    fs.existsSync(exe),
    "Install the isolated QA build in build/film-qa",
  );
  fs.mkdirSync(join(process.env.APPDATA, "com.ssui.film.qa"), {
    recursive: true,
  });
  if (fs.existsSync(settings))
    assert.equal(JSON.parse(fs.readFileSync(settings)).root.version, "film-qa");
  fs.writeFileSync(
    settings,
    JSON.stringify({
      root: {
        path: process.cwd(),
        version: "film-qa",
        host: "127.0.0.1",
        port,
        externalServer: true,
      },
    }),
  );
  const host = spawn(
    resolve(".venv/Scripts/python.exe"),
    ["-m", "tests.film_host", String(port)],
    {
      stdio: "inherit",
      windowsHide: true,
      env: { ...process.env, SSUI_FILM_TOKEN: "" },
    },
  );
  const browser = await chromium.launch({
    args: ["--enable-unsafe-swiftshader"],
  });
  let app, desktop;
  try {
    const url = "http://127.0.0.1:" + port + "/film_studio/";
    for (let i = 0; i < 100; i++) {
      if (
        await fetch(url)
          .then((r) => r.ok)
          .catch(() => false)
      )
        break;
      await delay(150);
    }
    const page = await browser.newPage();
    page.on("dialog", (d) => d.accept("跨端接管"));
    await page.goto(url);
    await page.click("[data-action=new]");
    await page.waitForSelector("[data-action=release]");
    const pid = await page.inputValue("#library");
    app = spawn(exe, [], {
      windowsHide: true,
      env: {
        ...process.env,
        WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS:
          "--remote-debugging-port=" +
          debug +
          " --remote-debugging-address=127.0.0.1",
      },
    });
    for (let i = 0; i < 100; i++) {
      if (app.exitCode !== null) throw Error("QA app exited");
      if (
        await fetch("http://127.0.0.1:" + debug + "/json/version")
          .then((r) => r.ok)
          .catch(() => false)
      )
        break;
      await delay(200);
    }
    desktop = await chromium.connectOverCDP("http://127.0.0.1:" + debug);
    const shell = desktop.contexts()[0].pages()[0];
    shell.on("pageerror", (e) => console.error(e.message));
    await shell.click('[aria-label="Film Studio"]');
    const film = shell.frameLocator('iframe[src*="/film_studio/"]');
    await film.locator("#library").selectOption(pid);
    await film.locator("[data-action=ask]").click();
    await page.click("[data-action=grant]");
    await film.locator("[data-action=release]").waitFor();
    await film.locator('#shots [data-clip="2"]').click();
    assert.equal(await film.locator("#tc").textContent(), "00:03:00");
    assert.equal(await film.locator("#camera").inputValue(), "2");
    assert.equal(await film.locator("#speed").inputValue(), "1");
    await film.locator("#speed").selectOption("0.5");
    await film.locator("#save").click();
    await page.waitForFunction(() =>
      document.querySelector("#total").textContent.startsWith("168"),
    );
    await shell.screenshot({ path: "output/film-real/desktop.png" });
    await page.reload();
    await page.selectOption("#library", pid);
    await page.waitForFunction(() =>
      document.querySelector("#total").textContent.startsWith("168"),
    );
    console.log(
      "Browser -> WebView2 transfer -> native edit -> browser reload OK",
    );
    if (process.argv.includes("--studio")) {
      const chooser = page.waitForEvent("filechooser");
      await page.click("[data-action=import]");
      await (await chooser).setFiles("output/film-real/both/controlled.ssfilm.zip");
      await page.waitForFunction(() =>
        document.querySelector(".sound canvas")?.width === 2048 &&
        [...document.querySelectorAll("#track .thumb")].every(el => el.style.backgroundImage),
      );
      const controlled = await page.inputValue("#library");
      await page.click("[data-action=release]");
      await page.waitForSelector("[data-action=ask]");
      await shell.reload();
      await shell.click('[aria-label="Film Studio"]');
      await film.locator("#library").selectOption(controlled);
      await film.locator('#shots [data-clip="1"]').click();
      for(let i=0;i<18;i++) await film.locator("[data-action=next]").click();
      await film.locator("[data-action=dual]").click();
      await film.locator("#proof").selectOption("depth");
      await film.locator('#screen[data-guide="depth"] #proofFrame:visible').waitFor();
      await film.locator("#monitor:visible").waitFor();
      await film.locator('[data-panel="generation"]').click();
      await film.locator("#guide").selectOption("both");
      await film.locator("#seed").fill("145");
      await shell.screenshot({ path: "output/film-real/desktop-control.png", scale:"css" });
      console.log("Controlled project -> native WebView2 depth and Take OK");
    }
  } finally {
    if (desktop) await desktop.close();
    if (app) app.kill();
    await browser.close();
    host.kill();
  }
}
test().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
