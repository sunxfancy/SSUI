import { readFile, readTextFile, readDir, exists } from '@tauri-apps/plugin-fs';
import { join } from '@tauri-apps/api/path';
import { getApiBaseUrl } from './services/apiBase';

export const defaults = {
  kind: 'ssui.loratrain',
  version: 1,
  family: 'SD1',
  base: '',
  name: 'adapter',
  trigger: '',
  directory: '',
  steps: 100,
  rank: 4,
  resolution: 512,
  seed: 42,
  lr: 0.0001,
  interval: 0,
  pause_at: 0,
  samples: [] as { path: string; caption: string }[],
};
export type Config = typeof defaults;
export type Guide = ReturnType<typeof guide>;
export const guide = (kind: string) => ({
  kind,
  path: '',
  source: '',
  image: '',
  encoder: '',
  weight: 0.7,
  begin: 0,
  end: 1,
  preprocess: kind === 'IP' ? 'none' : 'canny',
  edges: '',
});
export type State = {
  phase: string;
  preview?: string;
  error?: string;
  path?: string;
  losses?: number[];
  checkpoints?: string[];
  resumeSteps?: number[];
  step?: number;
  memory?: number;
  eta?: number;
};
export type Preset = { base: string; family: string; path: string; trigger: string };
export function parseConfig(text: string): Config {
  const data = { pause_at: 0, ...JSON.parse(text) };
  if (
    !data ||
    Object.keys(defaults).some((k) => typeof data[k] !== typeof defaults[k as keyof Config]) ||
    data.kind !== defaults.kind ||
    data.version !== 1 ||
    !['SD1', 'SDXL'].includes(data.family) ||
    !Array.isArray(data.samples) ||
    data.samples.some(
      (s: Config['samples'][number]) => typeof s?.path !== 'string' || typeof s.caption !== 'string',
    )
  )
    throw Error('无法识别的 .loratrain 文件');
  return Object.fromEntries(Object.keys(defaults).map((k) => [k, data[k]])) as Config;
}
export async function api<T>(url: string, body?: unknown): Promise<T> {
  const response = await fetch(
    getApiBaseUrl() + '/api/' + url,
    body === undefined
      ? {}
      : {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(body),
        },
  );
  if (!response.ok) {
    const error = await response.json().catch(() => ({ detail: response.statusText }));
    throw Error(
      Array.isArray(error.detail)
        ? error.detail.map((e: { loc: string[]; msg: string }) => e.loc.join('.') + ' ' + e.msg).join('\n')
        : error.detail,
    );
  }
  return response.json();
}
export const filename = (path: string) => path.split(/[\\/]/).pop() || path;
export const asImage = (blob: Blob) =>
  new Promise<string>((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result));
    reader.onerror = () => reject(reader.error);
    reader.readAsDataURL(blob);
  });
export async function image(path: string) {
  if (path.startsWith('data:image/')) return path;
  if (!/\.(png|jpe?g|webp)$/i.test(path)) throw Error('请选择 PNG、JPEG 或 WebP 图像');
  return asImage(
    new Blob([new Uint8Array(await readFile(path))], { type: 'image/' + path.split('.').pop() }),
  );
}
export async function dataset(directory: string) {
  const rows = [];
  for (const file of await readDir(directory)) {
    if (!file.isFile || !/\.(png|jpe?g|webp)$/i.test(file.name)) continue;
    const path = await join(directory, file.name);
    const txt = path.replace(/\.[^.]+$/, '.txt');
    rows.push({ path, caption: (await exists(txt)) ? await readTextFile(txt) : '' });
  }
  if (!rows.length) throw Error('目录内没有可用图片');
  return rows.sort((a, b) => a.path.localeCompare(b.path));
}
