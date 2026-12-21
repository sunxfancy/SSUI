import { test, expect, type Page } from '@playwright/test';
import { cpSync, readFileSync, readdirSync, writeFileSync, unlinkSync } from 'node:fs';
import path from 'node:path';

async function upload(page: Page, project: string, width: number) {
  const buffer = Buffer.from(await page.evaluate(w => {
    const canvas = document.createElement('canvas');
    canvas.width = w;
    canvas.height = 2;
    const ctx = canvas.getContext('2d')!;
    ctx.fillStyle = '#123456';
    ctx.fillRect(0, 0, w, 2);
    ctx.fillStyle = '#abcdef';
    ctx.fillRect(1, 0, 1, 1);
    return canvas.toDataURL().split(',')[1];
  }, width), 'base64');
  const name = 'input-' + width + '.png';
  const response = page.waitForResponse(r => r.url().includes('/files/upload?'));
  await page.getByLabel('Upload image').setInputFiles({ name, mimeType: 'image/png', buffer });
  const uploaded = await (await response).json();
  expect(uploaded.success).toBe(true);
  expect(path.resolve(uploaded.path)).toBe(path.join(project, 'input', name));
  expect(readFileSync(uploaded.path)).toEqual(buffer);
  await expect(page.getByAltText('preview')).toHaveAttribute('src', new RegExp(name));
}

async function openWorkflow(page: Page, script: string) {
  const prepare = page.waitForResponse(r => r.url().includes('/api/prepare?'));
  await page.goto('/functional_ui/?path=' + encodeURIComponent(script));
  const run = page.getByRole('button', { name: '运行 generate' });
  await expect(run).toBeVisible();
  expect(await (await prepare).json()).not.toHaveProperty('error');
  await page.getByRole('tab', { name: 'ImageUploader' }).click();
  return run;
}

type GenerationTask = { id: string; status: string; meta: { script: string } };

test('real workflow recovers from failure and queue cancellation, then renders transformed PNG', async ({ page, request }, info) => {
  const project = info.outputPath('project');
  cpSync(path.join(__dirname, 'project'), project, { recursive: true });
  const script = path.join(project, 'transform.py');
  const run = await openWorkflow(page, script);
  await upload(page, project, 1);
  await run.click();
  await expect(page.getByRole('alert')).toContainText('Image must be at least two pixels wide');

  await upload(page, project, 3);
  const second = await page.context().newPage();
  const secondRun = await openWorkflow(second, script);
  await upload(second, project, 4);
  const gate = path.join(project, 'hold');
  writeFileSync(gate, '');
  const execute = page.waitForResponse(r => r.url().includes('/api/execute?'));
  await run.click();
  const tasks = async (): Promise<GenerationTask[]> => {
    const response = await request.get('/api/tasks?kind=generation');
    const { items } = await response.json();
    return items.filter((t: GenerationTask) => path.resolve(t.meta.script) === script);
  };
  try {
    await test.step('cancel a queued copy while the original is running', async () => {
      await expect.poll(async () => (await tasks()).map(t => t.status))
        .toEqual(['completed', 'failed', 'completed', 'processing']);
      const queued = second.waitForResponse(r => r.url().includes('/api/execute?'));
      await secondRun.click();
      await expect.poll(async () => (await tasks()).some(t => t.status === 'waiting')).toBe(true);
      const { id } = (await tasks()).find(t => t.status === 'waiting')!;
      const update = await page.evaluate(async taskId => {
        const socket = new WebSocket('/ws');
        try {
          const received = new Promise(resolve => {
            socket.onmessage = event => {
              const message = JSON.parse(event.data);
              if (message.type === 'task_update' && message.task.id === taskId) resolve(message.task);
            };
          });
          await new Promise(resolve => socket.addEventListener('open', resolve, { once: true }));
          const response = await fetch('/api/tasks/' + taskId + '/cancel', { method: 'POST' });
          if (!(await response.json()).success) throw new Error('Queued cancellation rejected');
          return await received;
        } finally {
          socket.close();
        }
      }, id);
      expect(update).toMatchObject({ id, status: 'cancelled' });
      expect(await (await queued).json()).toEqual({ cancelled: true });
      await expect(second.getByText('任务已取消')).toBeVisible();
    });
  } finally {
    unlinkSync(gate);
  }
  const results = await (await execute).json();
  expect(results).toMatchObject([{ type: 'image', path: expect.any(String) }]);
  const output = results[0].path;
  expect(path.dirname(path.resolve(output))).toBe(path.join(project, 'output'));
  const image = page.getByAltText('placeholder');
  await expect(image).toBeVisible();
  const src = await image.evaluate(img => (img as HTMLImageElement).src);
  expect(new URL(src).searchParams.get('path')).toBe(output);
  expect(await (await request.get(src)).body()).toEqual(readFileSync(output));
  expect(await image.evaluate(async (img: HTMLImageElement) => {
    await img.decode();
    const ctx = document.createElement('canvas').getContext('2d')!;
    ctx.drawImage(img, 0, 0);
    return [img.naturalWidth, img.naturalHeight, ...ctx.getImageData(0, 0, 2, 1).data];
  })).toEqual([2, 1, 237, 203, 169, 255, 84, 50, 16, 255]);
  await test.step('executor accepts new work after cancellation', async () => {
    const retry = second.waitForResponse(r => r.url().includes('/api/execute?'));
    await secondRun.click();
    const [next] = await (await retry).json();
    await expect(second.getByText('任务已取消')).toBeHidden();
    await expect(second.getByAltText('placeholder')).toBeVisible();
    expect(next.path).not.toEqual(output);
    expect(readFileSync(next.path)).toEqual(readFileSync(output));
    expect(readdirSync(path.dirname(output)).sort())
      .toEqual([path.basename(output), path.basename(next.path)].sort());
    expect((await tasks()).map(t => t.status))
      .toEqual(['completed', 'failed', 'completed', 'completed', 'cancelled', 'completed']);
  });
});
