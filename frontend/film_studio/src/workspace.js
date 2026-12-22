import { media, video } from "./media.js";
import { length, sceneFor } from "../../../packages/film-engine/index.js";

const $ = (id) => document.getElementById(id);
const paths = {
  undo: "M9 5 3 11l6 6M4 11h10q6 0 6 8",
  redo: "m15 5 6 6-6 6m5-6H10q-6 0-6 8",
  split:
    "M8 9 20 20M8 15 20 4M9 6a3 3 0 1 1-6 0 3 3 0 1 1 6 0M9 18a3 3 0 1 1-6 0 3 3 0 1 1 6 0",
  left: "M20 12H4m7-7-7 7 7 7",
  right: "M4 12h16m-7-7 7 7-7 7",
  remove: "M4 6h16M9 6V3h6v3M6 6l1 15h10l1-15M10 10v7m4-7v7",
  back: "M5 5v14M19 5 8 12l11 7Z",
  next: "M19 5v14M5 5l11 7-11 7Z",
  save: "M4 3h13l4 4v14H4ZM8 3v7h9V3M8 21v-7h9v7",
  final: "M4 14v6h16v-6M12 16V3m-5 5 5-5 5 5",
  take: "M3 5h13v14H3zm13 5 5-3v10l-5-3",
  audio:
    "M9 17V6l11-3v12M9 17a3 3 0 1 1-6 0 3 3 0 1 1 6 0m11-2a3 3 0 1 1-6 0 3 3 0 1 1 6 0",
  fit: "M3 9V3h6m6 0h6v6m0 6v6h-6m-6 0H3v-6",
  guidesOverlay: "M3 5h18v14H3zM9 5v14m6-14v14M3 10h18M3 14h18",
};
export function tool(action, title, label = "") {
  return `<button data-action="${action}" title="${title}" aria-label="${title}"><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linejoin="round" stroke-linecap="round"><path d="${paths[action]}"/></svg>${label}</button>`;
}

export function setupWorkspace() {
  const root = $("app");
  for (const [selector, k] of [
    [".left", "left"],
    [".right", "right"],
    ["footer", "bottom"],
  ]) {
    const handle = document.createElement("div");
    handle.className = "resize";
    handle.title = "拖动调整面板 · 双击复位";
    document.querySelector(selector).append(handle);
    const variable = "--" + k;
    const reset = () => {
      root.style.removeProperty(variable);
      localStorage.removeItem("film." + k);
    };
    const restore = localStorage.getItem("film." + k);
    if (restore) root.style.setProperty(variable, restore);
    handle.ondblclick = reset;
    handle.onpointerdown = (e) => {
      handle.setPointerCapture(e.pointerId);
      handle.onpointermove = (event) => {
        if (!handle.hasPointerCapture(e.pointerId)) return;
        const pos =
          k === "left"
            ? event.clientX
            : k === "right"
              ? innerWidth - event.clientX
              : innerHeight - event.clientY;
        const min = k === "right" ? 220 : 190;
        const size =
          Math.round(
            Math.max(
              min,
              Math.min(
                pos,
                k === "bottom" ? innerHeight * 0.48 : innerWidth * 0.31,
              ),
            ),
          ) + "px";
        root.style.setProperty(variable, size);
        localStorage.setItem("film." + k, size);
      };
    };
  }
  document.querySelectorAll("[data-panel]").forEach((btn) => {
    btn.onclick = () => {
      const section = $(btn.dataset.panel);
      const body = section.parentElement;
      body.scrollTop +=
        section.getBoundingClientRect().top - body.getBoundingClientRect().top;
    };
  });
  for (const body of document.querySelectorAll(".panelBody")) {
    const tabs = [...body.parentElement.querySelectorAll("[data-panel]")];
    const update = () => {
      const current =
        tabs
          .filter(
            (b) =>
              $(b.dataset.panel).getBoundingClientRect().top <=
              body.getBoundingClientRect().top + 10,
          )
          .at(-1) || tabs[0];
      tabs.forEach((t) => t.classList.toggle("on", t === current));
    };
    body.onscroll = update;
    update();
  }
  $("ruler").onpointerdown = (e) => {
    const bar = $("ruler");
    bar.setPointerCapture(e.pointerId);
    const seek = (event) => {
      const rect = bar.getBoundingClientRect();
      $("seek").value = Math.floor(
        ((event.clientX - rect.x) / rect.width) * (Number($("seek").max) + 1),
      );
      $("seek").dispatchEvent(new Event("input"));
    };
    bar.onpointermove = (event) => {
      if (bar.hasPointerCapture(e.pointerId)) seek(event);
    };
    seek(e);
  };
  $("zoom").oninput = () => {
    $("lane").style.width = $("zoom").value + "%";
    $("ruler").dataset.frames = "";
    ruler(Number($("seek").max) + 1);
  };
  new ResizeObserver(() => ruler(Number($("seek").max) + 1)).observe($("lane"));
}
export function ruler(n) {
  const el = $("ruler"),
    width = el.clientWidth;
  if (!width || el.dataset.frames === n + "/" + width) return;
  el.dataset.frames = n + "/" + width;
  const step =
    [1, 2, 3, 6, 12, 24, 48, 72, 120, 240, 480, 720, 1440, 2880, 7200].find(
      (s) => (width * s) / n >= 78,
    ) || Math.ceil(n / 10);
  el.replaceChildren();
  for (let i = 0; i < n; i += step) {
    const tick = document.createElement("span");
    tick.style.left = (100 * i) / n + "%";
    tick.textContent = [Math.floor(i / 1440), Math.floor(i / 24) % 60, i % 24]
      .map((v) => String(v).padStart(2, "0"))
      .join(":");
    el.append(tick);
  }
  el.style.backgroundSize = (width * step) / n / 4 + "px 6px";
}

const images = new Map(),
  waves = new Map();
function cached(store, key, loader) {
  if (!store.has(key)) {
    if (store.size >= 80) store.delete(store.keys().next().value);
    store.set(
      key,
      loader().catch(() => {
        store.delete(key);
        return null;
      }),
    );
  }
  return store.get(key);
}

async function thumbnail(key, at) {
  const v = await video(key);
  try {
    if (at > 0 && Number.isFinite(v.duration))
      await new Promise((ok, fail) => {
        v.onseeked = ok;
        v.onerror = fail;
        v.currentTime = Math.max(0, Math.min(at / 24, v.duration - 0.04));
      });
    return still(v);
  } finally {
    URL.revokeObjectURL(v.src);
  }
}
function still(src) {
  const canvas = document.createElement("canvas");
  canvas.width = 176;
  canvas.height = 99;
  canvas.getContext("2d").drawImage(src, 0, 0, 176, 99);
  return canvas.toDataURL("image/jpeg", 0.86);
}
async function envelope(key) {
  const ctx = new OfflineAudioContext(1, 1, 12000);
  const sound = await ctx.decodeAudioData(
    await (await media(key)).arrayBuffer(),
  );
  const samples = sound.getChannelData(0);
  const peaks = new Float32Array(2048);
  for (let i = 0; i < samples.length; i++) {
    const j = Math.floor((i * peaks.length) / samples.length);
    peaks[j] = Math.max(peaks[j], Math.abs(samples[i]));
  }
  return { peaks, seconds: sound.duration };
}
let revision = 0;
const previs = new Map();
export async function populate(p, clips, tracks, n, draw) {
  const generation = ++revision;
  ruler(n);
  const audio = $("audioLanes");
  audio.replaceChildren();
  for (const [i, t] of tracks.entries()) {
    const row = document.createElement("div"),
      bar = document.createElement("div"),
      wave = document.createElement("canvas");
    row.className = "sound";
    bar.className = t.muted ? "muted" : "";
    bar.title = p.assets[t.key].name;
    bar.textContent = bar.title;
    bar.style.left = (t.offset / n) * 100 + "%";
    bar.onpointerdown = (e) => {
      bar.setPointerCapture(e.pointerId);
      const target = $("audio" + (i ? i + "_" : "") + "0");
      const offset = (event) =>
        t.offset +
        Math.round(((event.clientX - e.clientX) * n) / row.clientWidth);
      bar.onpointermove = (event) => {
        if (!bar.hasPointerCapture(e.pointerId)) return;
        bar.style.left = (offset(event) / n) * 100 + "%";
        $("notice").textContent =
          "声轨 " + (i + 1) + " · 偏移 " + offset(event) + " 帧";
      };
      bar.onpointerup = (event) => {
        const field = $(target.id);
        if (!field || offset(event) === t.offset) return;
        field.value = offset(event);
        field.dispatchEvent(new Event("change", { bubbles: true }));
      };
      bar.onpointercancel = () => (bar.style.left = (t.offset / n) * 100 + "%");
    };
    row.append(bar);
    audio.append(row);
    bar.append(wave);
    cached(waves, t.key, () => envelope(t.key)).then((data) => {
      if (!data || !row.isConnected) return;
      const { peaks, seconds } = data;
      bar.style.width = (seconds * 2400) / n + "%";
      wave.width = peaks.length;
      wave.height = 64;
      const ctx = wave.getContext("2d");
      ctx.fillStyle = "#93eed3";
      const scale = 30 / Math.max(0.001, ...peaks);
      peaks.forEach((v, x) =>
        ctx.fillRect(x, 32 - v * scale, 1, 1 + v * scale * 2),
      );
    });
  }
  $("audioLabels").replaceChildren();
  for (let i = 0; i < Math.max(1, tracks.length); i++) {
    const label = document.createElement("button");
    label.textContent = "A" + (i + 1);
    label.title = "查看声音素材";
    label.onclick = () => document.querySelector('[data-panel="bin"]').click();
    $("audioLabels").append(label);
  }
  for (const [i, c] of clips.entries()) {
    if (revision !== generation) return;
    const nodes = document.querySelectorAll('[data-clip="' + i + '"] .thumb');
    let url;
    const at = c.start + Math.floor((c.end - c.start) * 0.7);
    if (c.take) {
      const offset = at - (c.origin ?? c.start);
      url = await cached(images, c.take + ":" + offset, () =>
        thumbnail(c.take, offset),
      );
    } else {
      const scene = sceneFor(p, c);
      const k = JSON.stringify([
        at,
        c.camera,
        p.bodies,
        scene.poses,
        scene.rigs,
        scene.cameraKeys,
        scene.partner,
        scene.targets,
        scene.reach,
        scene.follow,
        scene.cameraLocks,
        scene.motionLayers?.map((l) => [
          l.name,
          l.start,
          l.muted,
          l.weight,
          l.region,
          l.frames[at - l.start],
        ]),
      ]);
      if (!previs.has(k)) {
        if (previs.size > 80) previs.clear();
        previs.set(k, draw.still(scene, at, c.camera, still));
      }
      url = previs.get(k);
    }
    if (url)
      nodes.forEach((el) => (el.style.backgroundImage = "url(" + url + ")"));
    if (i % 4 === 3) await new Promise(requestAnimationFrame);
  }
}
