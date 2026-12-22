export const cameras = ["全景", "面部", "戒指"];
export const sceneFor = (project, clip) =>
  clip.scene ? project.scenes[clip.scene] : project;
export function sample(name = "空房间") {
  const clip = (camera, start, end) => ({ camera, start, end, speed: 1 });
  return {
    format: 1,
    name,
    script: "男人停下脚步，看见桌上的戒指。",
    fps: 24,
    rigs: [
      [3.5, 2.3, 5, 0, 1, 0, 38],
      [0, 1.7, 1.55, 0, 1.59, 0, 65],
      [1.14, 1.19, 1.51, 1, 0.855, 1, 65],
    ],
    poses: [
      { frame: 0, x: -2, head: 0, arm: 0 },
      { frame: 48, x: 0, head: 0, arm: 0 },
      { frame: 72, x: 0, head: 0.45, arm: 0.32 },
    ],
    sequences: [
      {
        name: "跟随人物",
        clips: [
          clip(0, 0, 48),
          clip(1, 48, 72),
          clip(2, 72, 96),
          clip(1, 96, 144),
        ],
      },
      {
        name: "提前揭示",
        clips: [
          clip(2, 0, 24),
          clip(0, 0, 48),
          clip(1, 48, 72),
          clip(1, 96, 144),
        ],
      },
    ],
  };
}
export const length = (c) => Math.ceil((c.end - c.start) / c.speed);
export const duration = (clips) => clips.reduce((n, c) => n + length(c), 0);
export function locate(clips, frame) {
  for (const [index, clip] of clips.entries()) {
    if (frame < length(clip))
      return {
        clip,
        index,
        source:
          clip.start + mapFrame(frame, [24, 1], [24, 1], [clip.speed * 2, 2]),
      };
    frame -= length(clip);
  }
  throw RangeError("帧超出序列");
}
export function pose(keys, f) {
  const a = keys.findLast((k) => k.frame <= f) ?? keys[0],
    b = keys.find((k) => k.frame > f) ?? a;
  const t = (f - a.frame) / (b.frame - a.frame || 1);
  return Object.fromEntries(
    ["x", "head", "arm"].map((k) => [k, a[k] + (b[k] - a[k]) * t]),
  );
}
export function validate(p) {
  if (p.bodies !== undefined) {
    const validMap = o => o && typeof o === "object" && !Array.isArray(o);
    if (!validMap(p.bodies) || !Object.entries(p.bodies).every(([role,body]) =>
      ["lead","partner"].includes(role) && validMap(body) &&
      Object.entries(body).every(([key,x]) => {
        if (!Number.isInteger(x)) return false;
        if (key === "height") return x >= 145 && x <= 205;
        if (["gender","muscle","weight"].includes(key)) return x >= 0 && x <= 100;
        return ["torso","waist","hips","head","jaw","nose","arm","leg"].includes(key) && Math.abs(x)<=100;
      }))) throw Error("无效的人体参数");
  }
  if (
    p.format !== 1 ||
    p.fps !== 24 ||
    !p.sequences?.length ||
    !p.poses?.length ||
    p.rigs?.length !== 3 ||
    !Object.keys(p.assets || {}).every((k) => /^[0-9a-f]{64}$/.test(k)) ||
    !p.poses.every((k) =>
      [k.x, k.head, k.arm, k.frame].every(Number.isFinite),
    ) ||
    (p.reach &&
      (!Array.isArray(p.reach.xyz) ||
        p.reach.xyz.length !== 3 ||
        !p.reach.xyz.every(Number.isFinite))) ||
    !Object.values(p.cameraKeys || {}).every(
      (keys) =>
        Array.isArray(keys) &&
        keys.every(
          (k) =>
            Number.isInteger(k.frame) &&
            k.rig.length === 7 &&
            k.rig.every(Number.isFinite),
        ),
    ) ||
    !p.rigs.every((r) => r.length === 7 && r.every(Number.isFinite)) ||
    !p.sequences.every(
      (s) =>
        s.clips?.length &&
        s.clips.every(
          (c) =>
            (!c.scene || Object.hasOwn(p.scenes || {}, c.scene)) &&
            [0, 1, 2].includes(c.camera) &&
            [0.5, 1, 2].includes(c.speed) &&
            Number.isInteger(c.start) &&
            Number.isInteger(c.end) &&
            c.start >= 0 &&
            c.end > c.start &&
            c.end <= 14400,
        ),
    )
  )
    throw Error("工程参数不受支持");
  const seen = new Set();
  for (const item of [...p.sequences, ...p.sequences.flatMap((s) => s.clips)]) {
    if (!item.id || seen.has(item.id))
      item.id = Array.from(crypto.getRandomValues(new Uint32Array(4)), (x) =>
        x.toString(16).padStart(8, "0"),
      ).join("");
    seen.add(item.id);
  }
  return p;
}

export function mapFrame(frame, sourceRate, outputRate, speed = [1, 1]) {
  const [f, sn, sd, on, od, n, d] = [
    frame,
    ...sourceRate,
    ...outputRate,
    ...speed,
  ].map(BigInt);
  return Number((f * sn * od * n) / (sd * on * d));
}

export function storyboard(script, angles) {
  const lines = script
    .split(/\r?\n/)
    .map((line) => line.trim())
    .filter(Boolean);
  if (!lines.length || lines.length > 100)
    throw Error("剧本应包含 1 至 100 行分镜");
  if (
    angles &&
    (!Array.isArray(angles) ||
      angles.length !== lines.length ||
      angles.some((a) => ![1, 2, 3].includes(a)))
  )
    throw Error("机位数量或编号与分镜不符");
  let start = 0;
  return {
    name: angles ? "AI 分镜" : "剧本分镜",
    clips: lines.map((line, i) => {
      const [title, seconds = "2"] = line.split("|");
      const n = Math.round(Number(seconds) * 24);
      if (
        !title ||
        !Number.isInteger(n) ||
        n < 1 ||
        n > 2400 ||
        start + n > 14400
      )
        throw Error("分镜时长无效，请使用 描述|秒数");
      const clip = {
        title,
        start,
        end: start + n,
        speed: 1,
        camera: angles ? angles[i] - 1 : 0,
      };
      start += n;
      return clip;
    }),
  };
}

export function directorCut(sequence, order) {
  const clips = sequence.clips;
  if (
    !Array.isArray(order) ||
    order.length !== clips.length ||
    new Set(order).size !== clips.length ||
    order.some((i) => !Number.isInteger(i) || !clips[i - 1])
  )
    throw Error("导演方案应当恰好包含每个镜头一次");
  const locked = (i) => i === clips.length - 1 || clips[i].locked;
  const queue = order.filter((i) => !locked(i - 1));
  const next = clips.map((c, i) =>
    structuredClone(locked(i) ? c : clips[queue.shift() - 1]),
  );
  for (let i = 0; i < clips.length; i++)
    if (locked(i) && duration(next.slice(0, i)) !== duration(clips.slice(0, i)))
      throw Error("该方案会移动锁定镜头，请调整顺序");
  return { ...structuredClone(sequence), name: "导演版", clips: next };
}

export function openingCut(sequence, result) {
  const list = sequence.clips.map((_, i) => i + 1);
  if (
    !Array.isArray(result) ||
    result.length !== 1 ||
    !list.includes(result[0])
  )
    throw Error("请选择一个有效的开场镜头");
  const first = result[0];
  if (sequence.clips[first - 1].locked || first === list.length)
    throw Error("开场选择与锁定要求冲突");
  return directorCut(sequence, [first, ...list.filter((n) => n !== first)]);
}

export function transition(clip, source) {
  const span = Math.min(clip.fade || 0, Math.floor(length(clip) / 2));
  if (!span) return 1;
  return Math.min(
    1,
    (source - clip.start) / clip.speed / span,
    (clip.end - source - 1) / clip.speed / span,
  );
}

export function cameraAt(project, index, frame) {
  const keys = project.cameraKeys?.[index] || [];
  if (!keys.length) return project.rigs[index];
  const a = keys.findLast((k) => k.frame <= frame) ?? keys[0];
  const b = keys.find((k) => k.frame > frame) ?? a;
  const t = (frame - a.frame) / (b.frame - a.frame || 1);
  return a.rig.map((v, i) => v + (b.rig[i] - v) * t);
}

export function roll(clips, index, delta) {
  const a = clips[index],
    b = clips[index + 1];
  if (!b || ![a, b].every((c) => Number.isInteger(delta * c.speed)))
    throw Error("该切点无法移动整源帧");
  if (
    b.start + delta * b.speed < 0 ||
    length(a) + delta <= 0 ||
    length(b) - delta <= 0
  )
    throw Error("素材余量不足");
  a.end += delta * a.speed;
  b.start += delta * b.speed;
}

export function continuity(project, clips) {
  const notes = [];
  for (let i = 1; i < clips.length; i++) {
    const a = clips[i - 1],
      b = clips[i];
    if (a.scene !== b.scene) continue;
    const scene = sceneFor(project, a);
    if (a.camera === b.camera && a.end !== b.start)
      notes.push(i + " → " + (i + 1) + " 同机位跳切");
    const side = (c, f) => {
      const [x, , z] = cameraAt(scene, c.camera, f);
      const actor = pose(scene.poses, f).x;
      const [tx, tz] = scene.partner ?? [1, 1];
      return (tx - actor) * z - (x - actor) * tz;
    };
    if (side(a, a.end - 1) * side(b, b.start) < 0)
      notes.push(
        i +
          " → " +
          (i + 1) +
          (scene.partner ? " 跨越对话轴线" : " 跨越演员与戒指轴线"),
      );
  }
  return notes;
}
