import test from "node:test";
import assert from "node:assert/strict";
import { storyboard, duration } from "../../../packages/film-engine/index.js";
import { importMotion } from "../src/motion.js";

test("storyboard requires one valid camera per shot", () => {
  const script = "进屋|2\n低头|1\n戒指|1\n反应|2";
  const { clips } = storyboard(script, [1, 2, 3, 2]);
  assert.equal(duration(clips), 144);
  assert.equal(clips[2].start, 72);
  assert.equal(clips[2].camera, 2);
  assert.throws(() => storyboard(script, [1]));
  assert.throws(() => storyboard(script, [1, 2, 4, 2]));
});

test("BVH retargets root displacement and samples both limbs at 24 fps", () => {
  const chains = [["Neck", "Head"]];
  for (const side of ["Left", "Right"]) {
    chains.push([side + "UpLeg", side + "Leg", side + "Foot"]);
    chains.push([side + "Arm", side + "ForeArm", side + "Hand"]);
  }
  const joint = ([name, ...rest]) =>
    name
      ? `JOINT ${name}
{
OFFSET 0 -40 0
CHANNELS 3 Zrotation Xrotation Yrotation
${joint(rest)}
}`
      : "End Site\n{\nOFFSET 0 -10 0\n}";
  const rotations = Array(3 * chains.flat().length)
    .fill(0)
    .join(" ");
  const frames = importMotion(`HIERARCHY
ROOT Hips
{
OFFSET 0 0 0
CHANNELS 6 Xposition Yposition Zposition Zrotation Xrotation Yrotation
${chains.map(joint).join("\n")}
}
MOTION
Frames: 2
Frame Time: 0.5
0 0 0 0 0 0 ${rotations}
100 0 0 0 0 0 ${rotations}`);
  assert.equal(frames.length, 13);
  assert.equal(frames[6].root[0], 0.5);
  assert.equal(frames[12].LeftLeg[1], -1);
  assert.equal(frames[12].RightForeArm[1], -1);
});
