import { readFile, readTextFile, readDir, exists } from '@tauri-apps/plugin-fs';
import { join } from '@tauri-apps/api/path';
import { getApiBaseUrl } from './services/apiBase';

export const defaults = {
  kind: 'ssui.loratrain',
  version: 1,
  family: 'SD1',
  task: 't2v',
  low_base: '',
  high: { steps: 100, rank: 4, lr: 0.0001 },
  low: { steps: 100, rank: 4, lr: 0.0001 },
  base: '',
  name: 'adapter',
  trigger: '',
  directory: '',
  steps: 100,
  rank: 4,
  frames: 17,
  resolution: 512,
  seed: 42,
  lr: 0.0001,
  interval: 0,
  pause_at: 0,
  samples: [] as { path: string; caption: string; start_frame?: number }[],
};
export type Config = typeof defaults;
export function nextClip(sample: Config['samples'][number], frames: number) {
  const start_frame = (sample.start_frame ?? 0) + frames;
  if (!Number.isInteger(start_frame) || start_frame > 1000000 || start_frame < 0)
    throw Error('起始帧超出范围');
  return { ...sample, start_frame };
}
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
  expert?: string;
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
  const data = { high: defaults.high, low: defaults.low, low_base: '', task: 't2v', pause_at: 0, frames: 17, ...JSON.parse(text) };
  if (
    !data ||
    Object.keys(defaults).some((k) => typeof data[k] !== typeof defaults[k as keyof Config]) ||
    data.kind !== defaults.kind ||
    data.version !== 1 ||
    !['SD1', 'SDXL', 'Wan21', 'Wan22_5B', 'Wan22_A14B'].includes(data.family) ||
    !['t2v', 'i2v'].includes(data.task) ||
    [data.high, data.low].some(e => !e || !Number.isInteger(e.rank) || e.rank < 1 || e.rank > 128 ||
      !Number.isInteger(e.steps) || e.steps < 1 || e.steps > 99999 ||
      !Number.isFinite(e.lr) || e.lr <= 0 || e.lr > 0.1) ||
    (data.family === 'Wan22_A14B' && data.high.steps + data.low.steps > 100000) ||
    !Number.isInteger(data.frames) || data.frames < 5 || data.frames > 81 || data.frames % 4 !== 1 ||
    !Array.isArray(data.samples) ||
    data.samples.some(
      (s: Config['samples'][number]) => typeof s?.path !== 'string' || typeof s.caption !== 'string' ||
        (s.start_frame !== undefined && (!Number.isInteger(s.start_frame) || s.start_frame < 0 || s.start_frame > 1000000)),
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
export async function dataset(directory: string, video = false) {
  const supported = video ? /\.(mp4|mov|webm|avi)$/i : /\.(png|jpe?g|webp)$/i;
  const rows = [];
  for (const file of await readDir(directory)) {
    if (!file.isFile || !supported.test(file.name)) continue;
    const path = await join(directory, file.name);
    const txt = path.replace(/\.[^.]+$/, '.txt');
    rows.push({ path, caption: (await exists(txt)) ? await readTextFile(txt) : '' });
  }
  if (!rows.length) throw Error(video ? '目录内没有可用视频' : '目录内没有可用图片');
  return rows.sort((a, b) => a.path.localeCompare(b.path));
}
