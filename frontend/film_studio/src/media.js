import JSZip from "jszip";
import {
  duration,
  locate,
  transition,
  sceneFor,
} from "../../../packages/film-engine/index.js";

export async function chooseFile(accept) {
  const input = document.createElement("input");
  input.type = "file";
  input.accept = accept;
  return new Promise((resolve) => {
    input.onchange = () => resolve(input.files[0]);
    input.oncancel = () => resolve(null);
    input.click();
  });
}
export const token = () => ({ "X-Film-Token": sessionStorage.filmToken || "" });
export async function media(key) {
  const r = await fetch("/api/film/media/" + key, { headers: token() });
  if (!r.ok) throw Error("素材缺失或无权访问");
  return r.blob();
}
export async function pack(p) {
  const zip = new JSZip();
  zip.file("film.ssfilm.json", JSON.stringify(p));
  for (const key of Object.keys(p.assets || {}))
    zip.file(key, await media(key));
  return zip.generateAsync({ type: "blob" });
}
export async function unpack(file) {
  const zip = await JSZip.loadAsync(file);
  const project = JSON.parse(
    await zip.file("film.ssfilm.json").async("string"),
  );
  const blobs = [];
  for (const key of Object.keys(project.assets || {})) {
    if (!/^[a-f0-9]{64}$/.test(key) || !zip.file(key))
      throw Error("工程包素材不完整");
    blobs.push([key, await zip.file(key).async("blob")]);
  }
  return { project, blobs };
}
function event(el, name) {
  return new Promise((resolve, reject) => {
    el["on" + name] = resolve;
    el.onerror = () => reject(Error("浏览器无法解码素材"));
  });
}
export async function video(key) {
  const v = document.createElement("video");
  v.muted = true;
  v.controls = true;
  v.preload = "auto";
  const loaded = event(v, "loadeddata");
  v.src = URL.createObjectURL(await media(key));
  await loaded;
  return v;
}
export function tracks(sequence) {
  return [sequence.audio, ...(sequence.layers || [])].filter(Boolean);
}
export async function soundtrack(sequence, n) {
  const ctx = new OfflineAudioContext(1, n * 2000, 48000);
  for (const track of tracks(sequence)) {
    if (track.muted) continue;
    const src = ctx.createBufferSource(),
      gain = ctx.createGain();
    src.buffer = await ctx.decodeAudioData(
      await (await media(track.key)).arrayBuffer(),
    );
    gain.gain.value = track.gain ?? 1;
    src.connect(gain).connect(ctx.destination);
    src.start(Math.max(0, track.offset / 24), Math.max(0, -track.offset / 24));
  }
  const output = await ctx.startRendering();
  return Int16Array.from(
    output.getChannelData(0),
    (x) => Math.max(-1, Math.min(1, x)) * 32767,
  );
}
export async function encode(p, seq, final, draw, canvas, notify) {
  const cs = p.sequences[seq].clips,
    n = duration(cs);
  if (n > 2400) throw Error("单次导出上限 2400 帧");
  const zip = new JSZip(),
    out = document.createElement("canvas");
  out.width = 960;
  out.height = 540;
  const ctx = out.getContext("2d"),
    videos = new Map();
  try {
    if (final)
      for (const c of cs) {
        if (!c.take) throw Error("成片存在未选用素材的片段");
        if (!videos.has(c.take)) videos.set(c.take, await video(c.take));
        if (
          c.start < (c.origin ?? c.start) ||
          videos.get(c.take).duration < (c.end - (c.origin ?? c.start)) / 24
        )
          throw Error("候选视频长度不足");
      }
    if (tracks(p.sequences[seq]).length)
      zip.file(
        "audio",
        new Uint8Array((await soundtrack(p.sequences[seq], n)).buffer),
      );
    for (let f = 0; f < n; f++) {
      const { clip, source } = locate(cs, f);
      if (final) {
        const v = videos.get(clip.take);
        const ready = event(v, "seeked");
        v.currentTime = (source - (clip.origin ?? clip.start)) / 24;
        await ready;
        ctx.drawImage(v, 0, 0, 960, 540);
      } else {
        draw(sceneFor(p, clip), source, clip.camera);
        ctx.drawImage(canvas, 0, 0);
        ctx.fillStyle = "white";
        ctx.font = "16px monospace";
        ctx.fillText("PREVIEW  " + f, 28, 510);
      }
      const opacity = transition(clip, source);
      if (opacity < 1) {
        ctx.fillStyle = "rgba(0,0,0," + (1 - opacity) + ")";
        ctx.fillRect(0, 0, 960, 540);
      }
      zip.file(
        String(f),
        await new Promise((resolve) => out.toBlob(resolve, "image/jpeg", 0.94)),
      );
      notify("编码 " + (f + 1) + " / " + n);
    }
    return await zip.generateAsync({ type: "blob" });
  } finally {
    for (const v of videos.values()) URL.revokeObjectURL(v.src);
  }
}
