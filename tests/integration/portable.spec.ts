import { test, expect } from '@playwright/test';
import { execFileSync } from 'node:child_process';
import { copyFileSync, mkdirSync, writeFileSync } from 'node:fs';
import path from 'node:path';

function bundle(...args: string[]) {
  return execFileSync(process.execPath, [
    'dependencies/venv.cjs', 'python', '-m', 'server.workflow_bundle', ...args,
  ], { timeout: 30_000, encoding: 'utf8' });
}

test('the server rejects an unapproved project before discovery or scheduling', async ({ request }) => {
  const script_path = path.join(__dirname, 'project', 'transform.py');
  const meta = await request.get('/api/script', { params: { script_path } });
  expect((await meta.json()).functions.error).toContain('SSUI_TRUSTED_PROJECTS');
  for (const route of ['prepare', 'execute']) {
    const response = await request.post('/api/' + route, {
      params: { script_path, callable: 'generate' }, data: { params: {}, details: {} },
    });
    expect((await response.json()).error).toContain('SSUI_TRUSTED_PROJECTS');
  }
});

test('a reviewed workflow reproduces the source output in a clean project', async ({ page, request }, info) => {
  const source = info.outputPath('source');
  const target = info.outputPath('imported');
  const file = info.outputPath('portable.json');
  mkdirSync(source);
  copyFileSync(path.join(__dirname, 'project', 'ssproject.yaml'), path.join(source, 'ssproject.yaml'));
  const script = path.join(source, 'workflow.py');
  const parameters = path.join(source, 'parameters.json');
  writeFileSync(script, `from ssui import workflow
from ssui.config import SSUIConfig

config = SSUIConfig()

@workflow
def render(seed: int = 0) -> str:
    return f"sample-{seed}"
`);
  await page.goto('/functional_ui/?path=' + encodeURIComponent(script));
  const seed = page.locator('.functional-ui-column-input input:visible');
  await seed.fill('93');
  const pending = page.waitForResponse(r => r.url().includes('/api/execute?'));
  await page.getByRole('button', { name: '运行 render' }).click();
  const response = await pending;
  const original = await response.json();
  expect(original).toEqual(['sample-93']);
  await expect(page.getByText('sample-93', { exact: true })).toBeVisible();
  await seed.fill('15');
  await page.getByRole('button', { name: '恢复上次标量参数' }).click();
  await expect(seed).toHaveValue('93');

  const sent = response.request();
  const data = sent.postDataJSON();
  const headers = { 'X-SSUI-Task-Id': sent.headers()['x-ssui-task-id'] };
  const duplicate = await request.post(sent.url(), { headers, data });
  expect(await duplicate.json()).toEqual({ error: 'Task ID already exists' });
  writeFileSync(parameters, JSON.stringify(data.params));
  bundle('export', script, file, '--parameters', parameters, '--package', 'Pillow', '--callable', 'render');
  bundle('check', file);
  bundle('import', file, target, '--trust-script');
  expect(JSON.parse(bundle('run', target, '--trust-script', '--port', '17432'))).toEqual(original);
});
