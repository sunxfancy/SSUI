import { it, expect } from 'vitest';
import { parseConfig, defaults } from '../src/studio';

it('round trips captions, paths and training settings', () => {
  const c = { ...defaults, rank: 8, samples: [{ path: 'a.png', caption: '海岸' }] };
  expect(parseConfig(JSON.stringify(c))).toEqual(c);
});
it('rejects unrelated or incompatible config files', () => {
  for (const x of [{}, { ...defaults, version: 2 }, { ...defaults, samples: [null] }])
    expect(() => parseConfig(JSON.stringify(x))).toThrow();
});
