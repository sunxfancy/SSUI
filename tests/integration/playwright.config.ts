import { defineConfig } from '@playwright/test';
import path from 'node:path';

const baseURL = 'http://127.0.0.1:17432';
const common = {
  cwd: process.cwd(),
  reuseExistingServer: false,
  timeout: 120_000,
  env: {
    PYTHONUTF8: '1', PYTHONUNBUFFERED: '1',
    SSUI_TRUSTED_PROJECTS: path.join(__dirname, 'test-results'),
  },
};

export default defineConfig({
  testDir: '.',
  outputDir: './test-results',
  workers: 1,
  timeout: 60_000,
  expect: { timeout: 15_000 },
  reporter: 'list',
  use: {
    baseURL,
    channel: process.env.SSUI_TEST_BROWSER_CHANNEL,
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
  },
  webServer: [
    {
      ...common,
      command: 'node dependencies/venv.cjs python -m server --host 127.0.0.1 --port 17432',
      env: { ...common.env, SSUI_SCHEDULER_HOST: '127.0.0.1', SSUI_SCHEDULER_PORT: '17433' },
      url: baseURL + '/functional_ui/index.html',
    },
    {
      ...common,
      command: 'node dependencies/venv.cjs python -m ss_executor',
      env: { ...common.env, SSUI_SCHEDULER_URL: 'ws://127.0.0.1:17433/' },
      wait: { stderr: /注册成功/ },
    },
  ],
});
