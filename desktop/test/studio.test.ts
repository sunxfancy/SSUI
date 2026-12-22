import { it, expect } from 'vitest';
import { parseConfig, defaults, nextClip } from '../src/studio';

it('round trips captions, paths and training settings', () => {
  const c = { ...defaults, rank: 8, samples: [{ path: 'a.png', caption: '海岸' }] };
  expect(parseConfig(JSON.stringify(c))).toEqual(c);
});
it('rejects unrelated or incompatible config files', () => {
  for (const x of [{}, { ...defaults, version: 2 }, { ...defaults, samples: [null] }])
    expect(() => parseConfig(JSON.stringify(x))).toThrow();
});

it('keeps Wan video settings and rejects incompatible frame counts', () => {
  const c = { ...defaults, family: 'Wan21', frames: 17, samples: [{ path: 'a.mp4', caption: 'spin' }] };
  expect(parseConfig(JSON.stringify(c))).toEqual(c);
  expect(() => parseConfig(JSON.stringify({ ...c, frames: 6 }))).toThrow();
});

it('stores Wan 2.2 clip offsets and rejects invalid offsets', () => {
  const config = { ...defaults, family: 'Wan22_5B', samples: [{ path: 'a.mp4', caption: '', start_frame: 8 }] };
  expect(parseConfig(JSON.stringify(config))).toEqual(config);
  config.samples[0].start_frame = -1;
  expect(() => parseConfig(JSON.stringify(config))).toThrow();
});

it('adds an adjacent segment without mutating the original caption or offset', () => {
  const sample = { path: 'motion.mp4', start_frame: 5, caption: 'turn' };
  expect(nextClip(sample, 17)).toEqual({ ...sample, start_frame: 22 });
  expect(sample.start_frame).toBe(5);
  expect(() => nextClip({ ...sample, start_frame: 999999 }, 17)).toThrow();
});

it('persists two independent experts and reads old single-expert profiles', () => {
  const cfg = { ...defaults, family: 'Wan22_A14B', base: 'h.safetensors', low_base: 'l.safetensors',
    high: { steps: 2, lr: 0.001, rank: 2 }, low: { steps: 3, lr: 0.002, rank: 4 } };
  expect(parseConfig(JSON.stringify(cfg)).low).toEqual(cfg.low);
  expect(() => parseConfig(JSON.stringify({ ...cfg, high: { ...cfg.high, rank: 0 } }))).toThrow();
  expect(parseConfig(JSON.stringify({ ...defaults, high: undefined })).high).toEqual(defaults.high);
});
