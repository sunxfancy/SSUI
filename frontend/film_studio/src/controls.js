import JSZip from "jszip";
import { media } from "./media";

let archiveKey = "",
  archive,
  shown = "",
  proofCanvas;
export async function showGuide(guidance, channel, index, notice) {
  const screen = document.getElementById("screen");
  const key =
    guidance && channel ? guidance.asset + "/" + channel + "/" + index : "";
  if (key === shown) return;
  shown = key;
  if (!proofCanvas) {
    proofCanvas = document.createElement("canvas");
    proofCanvas.id = "proofFrame";
    proofCanvas.width = 960;
    proofCanvas.height = 540;
    screen.append(proofCanvas);
  }
  if (!key) {
    proofCanvas.hidden = true;
    screen.removeAttribute("data-guide");
    return;
  }
  try {
    if (archiveKey !== guidance.asset) {
      archiveKey = guidance.asset;
      archive = media(archiveKey).then((data) => JSZip.loadAsync(data));
    }
    const file = (await archive).file(channel + "/" + index + ".png");
    if (!file) throw Error("此镜头没有对应的控制帧");
    const bitmap = await createImageBitmap(await file.async("blob"));
    if (shown === key) {
      proofCanvas.getContext("2d").drawImage(bitmap, 0, 0);
      proofCanvas.hidden = false;
      screen.dataset.guide = channel;
    }
    bitmap.close();
  } catch (error) {
    if (key !== shown) return;
    proofCanvas.hidden = true;
    screen.removeAttribute("data-guide");
    archiveKey = "";
    notice(error.message);
  }
}
import { cameraAt } from "../../../packages/film-engine/index.js";

const links = [
  [1, 2],
  [1, 5],
  [2, 3],
  [3, 4],
  [5, 6],
  [6, 7],
  [1, 8],
  [8, 9],
  [9, 10],
  [1, 11],
  [11, 12],
  [12, 13],
  [1, 0],
  [0, 14],
  [14, 16],
  [0, 15],
  [15, 17],
];

function skeleton(actors) {
  const canvas = document.createElement("canvas");
  canvas.width = 960;
  canvas.height = 540;
  const ctx = canvas.getContext("2d");
  ctx.fillRect(0, 0, 960, 540);
  for (const actor of actors) {
    links.forEach(([i, j], k) => {
      const a = actor[i].uv,
        b = actor[j].uv;
      if (!a || !b) return;
      ctx.strokeStyle = `hsl(${20 * k},100%,32%)`;
      ctx.lineWidth = 9;
      ctx.beginPath();
      ctx.moveTo(...a);
      ctx.lineTo(...b);
      ctx.stroke();
    });
    actor.forEach(({ uv }, i) => {
      if (!uv) return;
      ctx.fillStyle = `hsl(${20 * i},100%,50%)`;
      ctx.beginPath();
      ctx.arc(...uv, 5, 0, 2 * Math.PI);
      ctx.fill();
    });
  }
  return canvas.toDataURL().split(",")[1];
}

export async function renderControls(draw, scene, clip, mode, progress) {
  const { start, end, camera } = clip;
  const count = Math.max(5, 1 + 4 * Math.ceil(((end - start) / 3 - 1) / 4));
  if (count > 81) throw Error("请先切分超过 81 个生成帧的镜头");
  const zip = new JSZip(),
    samples = [];
  const [x, y, z, a, b, c] = cameraAt(scene, camera, start);
  const focus = Math.max(0.1, Math.hypot(x - a, y - b, z - c));
  const channel = mode === "previs" ? "rgb" : "depth";
  for (let i = 0; i < count; i++) {
    const frame = Math.min(end - 1, start + 3 * i);
    const { image, sample } = draw.capture(
      scene,
      frame,
      camera,
      channel,
      focus,
    );
    samples.push(sample);
    if (mode === "both") {
      const rgb = draw.capture(scene, frame, camera, "rgb", focus);
      zip.file("rgb/" + i + ".png", rgb.image, { base64: true });
    }
    if (mode !== "pose")
      zip.file(channel + "/" + i + ".png", image, { base64: true });
    if (mode === "pose" || mode === "both" || mode === "cinema")
      zip.file("pose/" + i + ".png", skeleton(sample.actors), { base64: true });
    progress(i + 1, count);
    await new Promise((resolve) => setTimeout(resolve, 0));
  }
  zip.file(
    "camera.json",
    JSON.stringify({
      version: 1,
      fps: 8,
      sourceFps: 24,
      focus,
      camera,
      samples,
    }),
  );
  return zip.generateAsync({ type: "blob" });
}
