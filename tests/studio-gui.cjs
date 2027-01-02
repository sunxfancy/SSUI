const { chromium } = require('@playwright/test');
const assert = require('node:assert/strict');
const path = require('node:path');
async function test() {
  const browser = await chromium.connectOverCDP(process.env.STUDIO_CDP);
  try {
    const p = browser.contexts()[0].pages()[0];
    const pageErrors = [];
    p.on('pageerror', (e) => pageErrors.push(e.stack || String(e)));
    p.on('response', async (r) => {
      if (r.url().includes('/studio/') && (r.status() >= 400 || r.url().endsWith('/jobs')))
        console.log((await r.text()).slice(0, 500));
    });
    const click = (name) => p.getByRole('button', { name, exact: true }).click();
    const fill = (name, value) =>
      p
        .locator('.studio:visible')
        .getByLabel(name, { exact: name !== '正向提示词' })
        .fill(value);
    if (process.env.STUDIO_INSTALL) {
      const root = process.env.STUDIO_INSTALL;
      const fs = require('node:fs');
      if (fs.existsSync(path.join(root, '.venv')) && !process.env.STUDIO_RETRY)
        throw Error('Expected a fresh installation directory');
      await p.locator('#install-dir').fill(root);
      if (process.env.STUDIO_OFFLINE)
        await p.locator('#offline-installer-path').fill(process.env.STUDIO_OFFLINE);
      await p.screenshot({ path: 'build/clean-install-start.png' });
      await click('Install');
      const { setTimeout: delay } = require('node:timers/promises');
      let saved = false;
      let previous = '';
      for (let i = 0; i < 3600; i++) {
        if (p.isClosed() || !browser.isConnected()) break;
        const current = await p
          .locator('body')
          .innerText({ timeout: 5000 })
          .catch((e) => {
            if (p.isClosed() || !browser.isConnected()) return '';
            throw e;
          });
        if (current.includes('正在保存配置') || current.includes('安装成功完成')) saved = true;
        if (current !== previous) {
          console.log(current.slice(-450));
          previous = current;
        }
        if (current.includes('安装中止') || current.includes('安装过程出错'))
          throw Error(current.slice(-2000));
        await delay(250);
      }
      assert.ok(saved, 'Installer did not reach configuration save');
      assert.ok(fs.existsSync(path.join(root, 'server', 'studio_worker.py')));
      assert.ok(fs.existsSync(path.join(root, '.venv', 'Scripts', 'python.exe')));
      for (let i = 0; i < 90; i++) {
        const next = await chromium
          .connectOverCDP(process.env.STUDIO_CDP, { timeout: 1500 })
          .catch(() => null);
        if (next) {
          try {
            const page = next.contexts()[0]?.pages()[0];
            if (
              page &&
              (await page.locator('[data-app-state="ready"]').isVisible()) &&
              (await fetch('http://127.0.0.1:7422/api/available_models')
                .then((r) => r.ok)
                .catch(() => false))
            ) {
              await page.screenshot({ path: 'build/clean-install-finished.png' });
              console.log('Installer restarted; workspace and backend ready');
              return;
            }
          } finally {
            await next.close();
          }
        }
        await delay(1000);
      }
      throw Error('Installer did not restart a healthy app');
    }
    if (process.env.STUDIO_CANVAS) {
      const fs = require('node:fs');
      const file = path.resolve('build', 'studio-' + Date.now() + '.canvas');
      const image =
        'data:image/png;base64,' + fs.readFileSync('build/lora-comparison/base.png').toString('base64');
      fs.writeFileSync(file, JSON.stringify({ version: 1, image }), { flag: 'wx' });
      await click('图像生成');
      await p.locator('.studio:visible').getByText('从画布导入').click();
      await fill('画布文件', file);
      await click('打开画布');
      const frame = p.frameLocator('iframe[src*="/canvas/"]');
      await frame.locator('canvas').first().waitFor();
      await click('图像生成');
      await click('+ ControlNet');
      await click('画布当前图层');
      await p.getByAltText('导入图片').waitFor();
      await click('预览边缘');
      await p.locator('.studio:visible').getByAltText('Canny').waitFor();
      await p.locator('.studio:visible').getByAltText('Canny').scrollIntoViewIfNeeded();
      const edgeCount = await p
        .locator('.studio:visible')
        .getByAltText('Canny')
        .evaluate(async (img) => {
          await img.decode();
          const canvas = document.createElement('canvas');
          canvas.width = img.naturalWidth;
          canvas.height = img.naturalHeight;
          const context = canvas.getContext('2d');
          context.drawImage(img, 0, 0);
          const data = context.getImageData(0, 0, canvas.width, canvas.height).data;
          let count = 0;
          for (let i = 0; i < data.length; i += 4) if (data[i] > 127) count++;
          return count;
        });
      assert.ok(edgeCount > 100, 'Empty canvas edge preview');
      console.log('Canny pixels', edgeCount);
      await p.screenshot({ path: 'build/studio-canvas.png' });
      assert.deepEqual(pageErrors, []);
      console.log('Canvas layer and Canny preview passed');
      return;
    }
    const root = path.resolve('build/adapter-models');
    const xl = !!process.env.STUDIO_XL;
    const base = xl
      ? path.join(root, 'stabilityai/stable-diffusion-xl-base-1.0/sd_xl_base_1.0.safetensors')
      : process.env.SSUI_SD1_CHECKPOINT;
    const name = 'studio-' + Date.now();
    const result = p.locator('.studio:visible .result img');
    const stage = process.env.STUDIO_RESTART;
    if (stage) {
      const runName = process.env.STUDIO_NAME;
      const config = path.resolve('build', runName + '.loratrain');
      await click('LoRA 训练中心');
      if (stage === 'resume') {
        await fill('配置文件', config);
        await click('载入已有配置');
        const button = p.getByRole('button', { name: '从第 3 步续训', exact: true });
        await button.waitFor();
        assert.equal(await p.locator('.studio:visible').getByLabel('输出名称').inputValue(), runName);
        await button.click();
      } else {
        if (xl) await p.getByLabel('架构').selectOption('SDXL');
        await fill('底模路径', base);
        await fill('输出名称', runName);
        await fill('触发词', 'coaststyle');
        await fill('训练步数', '6');
        await fill('数据集目录', path.resolve('build/adapter-real/SD1/dataset'));
        await click('读取数据集');
        await p.getByAltText('lighthouse.png').waitFor();
        await fill('每 N 步保存 · 0 关闭', '3');
        if (stage === 'pause') await fill('指定步暂停 · 0 关闭', '3');
        await fill('配置文件', config);
        await click('保存配置');
        await p.getByText(/^已保存 /).waitFor();
        await click('开始训练');
      }
      const panel = p.locator('.studio:visible');
      if (stage === 'pause') {
        await p.getByRole('button', { name: '继续', exact: true }).waitFor({ timeout: 240000 });
        await panel.getByText('从第 3 步续训').waitFor();
      } else {
        await result.waitFor({ timeout: 300000 });
        await result.evaluate((i) => i.decode());
        assert.ok((await panel.innerText()).includes('6 步'));
        assert.ok((await panel.innerText()).includes(runName + '.safetensors'));
      }
      assert.deepEqual(pageErrors, []);
      await p.screenshot({ path: path.resolve('build', runName + '-' + stage + '.png') });
      console.log(stage, runName, await panel.locator('progress').getAttribute('value'));
      return;
    }
    const stack = !!process.env.STUDIO_STACK;
    if (stack) {
      await click('图像生成');
      await fill('底模路径', base);
      for (const [i, weight] of [process.env.STUDIO_STACK, process.env.STUDIO_SECOND].entries()) {
        await click('+ LoRA');
        await p.getByLabel('LoRA 路径', { exact: true }).nth(i).fill(weight);
        await p.getByLabel('权重', { exact: true }).nth(i).fill('0.55');
      }
    } else if (!process.env.STUDIO_CONTINUE) {
      await click('LoRA 训练中心');
      if (xl) await p.getByLabel('架构').selectOption('SDXL');
      await fill('底模路径', base);
      await fill('输出名称', name);
      await fill('触发词', 'coaststyle');
      await fill('训练步数', '6');
      await fill('数据集目录', path.resolve('build/adapter-real/SD1/dataset'));
      await click('读取数据集');
      await p.getByAltText('lighthouse.png').waitFor();
      await fill('每 N 步保存 · 0 关闭', '3');
      await fill('配置文件', path.resolve('build', name + '.loratrain'));
      await click('保存配置');
      await p.getByText(/^已保存 /).waitFor();
      await fill('输出名称', 'unsaved');
      await click('重新载入');
      await p.getByText('已重新载入').waitFor();
      assert.equal(await p.getByLabel('输出名称').inputValue(), name);
      await click('开始训练');
      await click('暂停');
      await p.getByRole('button', { name: '继续', exact: true }).waitFor({ timeout: 180000 });
      await click('继续');

      await result.waitFor({ timeout: 300000 });
      await p.screenshot({ path: 'build/studio-training' + (xl ? '-xl' : '') + '.png' });
      await p
        .getByText(name + '-3.safetensors', { exact: false })
        .first()
        .waitFor();
      await click('用于生成');
      await click('模型库');
      await p.getByPlaceholder('搜索模型、标签或触发词').fill(name);
      await p.getByAltText(name).waitFor();
      await click('☆');
      await p.getByRole('button', { name: '★', exact: true }).waitFor();
      await click('★');
      await fill('正向提示词', '');
      await click('+ coaststyle');
      assert.equal(
        await p.locator('.studio:visible').getByLabel('正向提示词', { exact: true }).inputValue(),
        'coaststyle',
      );
      await click('收起模型库');
    }
    await fill('正向提示词', 'coaststyle, lighthouse on a rocky coast');
    for (const kind of ['ControlNet', 'IP']) {
      await click('+ ' + kind);
      await fill(
        kind + ' 模型',
        path.join(
          root,
          kind === 'IP'
            ? xl
              ? 'h94/IP-Adapter/sdxl_models/ip-adapter_sdxl_vit-h.safetensors'
              : 'h94/IP-Adapter/models/ip-adapter_sd15.safetensors'
            : xl
              ? 'diffusers/controlnet-canny-sdxl-1.0'
              : 'lllyasviel/control_v11p_sd15_canny',
        ),
      );
      if (kind === 'IP') await fill('视觉编码器', path.join(root, 'h94/IP-Adapter/models/image_encoder'));
      await fill(kind + ' 参考图', path.resolve('build/lora-comparison/base.png'));
    }
    await click('预览边缘');
    await p.locator('.studio:visible').getByAltText('Canny').waitFor();
    if (stack) {
      for (const kind of ['ControlNet', 'IP']) {
        await click('+ ' + kind);
        for (const label of [kind + ' 模型', kind + ' 参考图', ...(kind === 'IP' ? ['视觉编码器'] : [])]) {
          const fields = p.getByLabel(label, { exact: true });
          await fields.nth(1).fill(await fields.first().inputValue());
        }
      }
      for (let i = 0; i < 4; i++) {
        await p
          .getByLabel(i < 2 ? '结束比例' : '开始比例', { exact: true })
          .nth(i)
          .fill('0.5');
      }
    }
    await p.locator('.studio:visible header').getByRole('button', { name: '生成图像', exact: true }).click();
    await result.waitFor({ timeout: 300000 });
    await result.evaluate((i) => i.decode());
    assert.deepEqual(await result.evaluate((i) => [i.naturalWidth, i.naturalHeight]), [512, 512]);
    await p.screenshot({ path: 'build/studio-generation' + (stack ? '-stack' : xl ? '-xl' : '') + '.png' });
    console.log(name, await p.locator('.studio:visible .result').innerText());
  } finally {
    await browser.close();
  }
}
test().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
