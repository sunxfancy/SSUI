import test from "node:test";
import {
  openingCut,
  directorCut,
  mapFrame,
  transition,
  validate,
} from "../../../packages/film-engine/index.js";
test("director preserves ending and locks; rational rates and transitions", () => {
  const p = validate(sample()),
    s = p.sequences[0];
  const cut = openingCut(s, [3]);
  assert.equal(cut.clips[0].camera, 2);
  assert.equal(s.clips[0].camera, 0);
  assert.deepEqual(cut.clips.at(-1), s.clips.at(-1));
  assert.throws(() => directorCut(s, [3, 1, 1, 4]));
  s.clips[1].locked = true;
  assert.throws(() => openingCut(s, [3]));
  assert.equal(mapFrame(30000, [24000, 1001], [30000, 1001]), 24000);
  assert.equal(transition({ ...s.clips[0], fade: 8 }, 4), 0.5);
});
import {
  cameraAt,
  roll,
  continuity,
} from "../../../packages/film-engine/index.js";
import assert from "node:assert/strict";
import {
  sample,
  duration,
  locate,
} from "../../../packages/film-engine/index.js";
test("two cuts and half speed", () => {
  const [a, b] = sample().sequences.map((s) => s.clips);
  assert.equal(duration(a), 144);
  assert.equal(locate(a, 71).clip.camera, 1);
  assert.equal(locate(a, 72).clip.camera, 2);
  assert.equal(locate(b, 0).clip.camera, 2);
  a[2].speed = 0.5;
  assert.equal(duration(a), 168);
  assert.equal(duration(b), 144);
  assert.equal(locate(a, 119).source, 95);
  assert.equal(locate(a, 120).source, 96);
});
test("camera interpolation, continuity and rolling edit", () => {
  const p = sample();
  p.cameraKeys = {
    0: [
      { frame: 0, rig: [1] },
      { frame: 12, rig: [5] },
    ],
  };
  assert.equal(cameraAt(p, 0, 6)[0], 3);
  delete p.cameraKeys;
  const cs = p.sequences[0].clips;
  roll(cs, 0, 3);
  assert.equal(cs[0].end, 51);
  assert.equal(cs[1].start, 51);
  assert.equal(duration(cs), 144);
  assert.ok(
    continuity(p, p.sequences[1].clips).some((x) => x.includes("跳切")),
  );
});
