import { BVHLoader } from "three/examples/jsm/loaders/BVHLoader.js";
import { AnimationMixer, Vector3, LoopOnce } from "three";

// Map world-space bone directions, so rest orientations and BVH rotation
// channel order need not match the puppet. Units come from leg length.
export function importMotion(text) {
  if (
    !text.includes("MOTION") ||
    !text.includes("Frames:") ||
    text.length > 8000000
  )
    throw Error("无效 BVH 或文件过大");
  const { clip, skeleton } = new BVHLoader().parse(text);
  if (!(clip.duration > 0 && clip.duration <= 60))
    throw Error("每层动作最长 60 秒");
  const root = skeleton.bones[0],
    mixer = new AnimationMixer(root);
  const motion = mixer.clipAction(clip);
  motion.setLoop(LoopOnce, 1);
  motion.clampWhenFinished = true;
  motion.play();
  const get = (name) => {
    const bone = skeleton.getBoneByName(name);
    if (!bone) throw Error("缺少关节 " + name);
    return bone;
  };
  const scale =
    0.8 /
    (get("LeftLeg").position.length() + get("LeftFoot").position.length());
  if (!Number.isFinite(scale)) throw Error("无效腿长");
  const pos = (name) => get(name).getWorldPosition(new Vector3());
  const xyz = (v) => v.toArray().map((n) => +n.toFixed(5));
  mixer.setTime(0);
  const origin = pos("Hips");
  const frames = [];
  for (let f = 0; f <= Math.floor(clip.duration * 24); f++) {
    mixer.setTime(f / 24);
    const frame = {
      root: xyz(pos("Hips").sub(origin).multiplyScalar(scale)),
      head: xyz(pos("Head").sub(pos("Neck")).normalize()),
    };
    for (const side of ["Left", "Right"]) {
      for (const [joint, end] of [
        ["UpLeg", "Leg"],
        ["Leg", "Foot"],
        ["Arm", "ForeArm"],
        ["ForeArm", "Hand"],
      ]) {
        frame[side + joint] = xyz(
          pos(side + end)
            .sub(pos(side + joint))
            .normalize(),
        );
      }
    }
    frames.push(frame);
  }
  return frames;
}

// SMPL-X body joints in metres, Y up, +Z forward. Accept computed positions
// only. No model files, pickled Python objects or licensed meshes are loaded.
export function importSmplJoints(text) {
  if (text.length > 8000000) throw Error("关节序列过大");
  const {fps,joints} = JSON.parse(text);
  if (!Array.isArray(joints) || !joints.length || !Number.isFinite(fps) ||
      fps < 1 || fps > 240 || joints.length > fps*60) throw Error("无效帧率或时长");
  for(const row of joints) {
    if(!Array.isArray(row) || row.length<22 || !row.slice(0,22).every(v=>
      Array.isArray(v) && v.length===3 && v.every(x=>Number.isFinite(x)&&Math.abs(x)<10000)))
      throw Error("每帧至少需要 22 个有效三维关节");
  }
  const origin=new Vector3(...joints[0][0]);
  return Array.from({length:Math.ceil(joints.length*24/fps)},(_,i)=>{
    const t=i*fps/24, k=Math.floor(t);
    const next=joints[k+1]||joints[k];
    const point=id=>new Vector3(...joints[k][id]).lerp(new Vector3(...next[id]),t-k);
    const axis=(a,b)=>{
      const v=point(b).sub(point(a));
      if(v.lengthSq()<1e-10) throw Error("骨段长度为零");
      return v.normalize().toArray();
    };
    const frame={root:point(0).sub(origin).toArray(),head:axis(12,15)};
    // Legacy motion tracks are named by screen side for a front-facing actor.
    for(const [j,side] of ["Right","Left"].entries()) {
      frame[side+"Arm"]=axis(16+j,18+j);
      frame[side+"ForeArm"]=axis(18+j,20+j);
      frame[side+"UpLeg"]=axis(1+j,4+j);
      frame[side+"Leg"]=axis(4+j,7+j);
    }
    return frame;
  });
}
