import { loadHuman, controls } from "./human";
import { tool, setupWorkspace, populate } from "./workspace";
import "./style.css";
import { showGuide } from "./controls";
import {
  cameraAt,
  sceneFor,
  directorCut,
  storyboard,
  openingCut,
  transition,
  roll,
  continuity,
} from "../../../packages/film-engine/index.js";
import {
  sample,
  validate,
  cameras,
  length,
  duration,
  locate,
  pose,
} from "../../../packages/film-engine/index.js";
import { stage } from "./scene";
import { renderControls } from "./controls";
import {
  token,
  chooseFile,
  video,
  pack,
  unpack,
  encode,
  media,
  tracks,
} from "./media";

const $ = (id) => document.getElementById(id);
const id = () =>
  Array.from(crypto.getRandomValues(new Uint8Array(20)), (x) =>
    x.toString(16).padStart(2, "0"),
  ).join("");
const session = id();
const esc = (x) =>
  String(x)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll('"', "&quot;");
const option = (x, i) => '<option value="' + i + '">' + esc(x) + "</option>";
const button = (action, title) =>
  '<button data-action="' + esc(action) + '">' + title + "</button>";
const time = (f) =>
  [Math.floor(f / 1440), Math.floor(f / 24) % 60, f % 24]
    .map((n) => String(n).padStart(2, "0"))
    .join(":");
let p = validate(sample()),
  pid = "",
  rev = 0,
  epoch = 0,
  edit = false,
  dirty = false,
  seq = 0,
  frame = 0,
  playing = false,
  busy = false;
let undo = [],
  redo = [],
  candidate = "",
  pendingSave = null;
const clips = () => p.sequences[seq].clips;
const current = () => locate(clips(), frame);
const scene = () => sceneFor(p, current().clip);
$("app").innerHTML = `
<header><strong><i></i>FILM <em>STUDIO</em></strong><select id="library" aria-label="工程"></select>
${button("blank", "新建")}${button("new", "示例工程")}${button("fork", "另存副本")}${button("import", "导入")}${button("export", "工程包")}
<span id="status"></span><div id="lock"></div><button id="save" data-action="save">保存</button>
${tool("final", "导出成片", "导出成片")}</header>
<main>
<aside class="left">
<nav><button data-panel="boardPanel">分镜</button><button data-panel="bin">素材池</button><button data-panel="story">剧本</button></nav>
<div class="panelBody">
<section id="boardPanel"><div class="row"><select id="variants" aria-label="序列版本"></select>${button("copy", "复制版")}</div>
<div id="shots"></div>${button("add", "＋ 添加镜头")}</section>
<section id="bin"><h3>素材池</h3><div class="row">${tool("take", "导入视频", "视频")}${tool("audio", "导入音频", "音频")}</div><div id="assets"></div></section>
<section id="story"><h3>剧本与导演</h3><textarea id="script" placeholder="每行一镜，描述|秒数"></textarea>
${button("board", "逐行拆镜")}${button("aiBoard", "AI 分镜")}${button("director", "AI 重剪")}${button("opening", "AI 选开场")}
<h3>项目设置</h3>${button("token", "设置主机访问码")}</section></div></aside>
<article>
<div class="viewerTitle"><b id="shot"></b><select hidden id="proof" aria-label="对照来源"><option value="">场景预演</option><option value="pose">姿态骨架</option><option value="depth">深度图</option><option value="rgb">重绘原帧</option></select><span>16:9　24 fps</span>${tool("guidesOverlay", "构图网格", "网格")}${tool("fit", "最大化监视器", "")}</div>
<div id="screen"><canvas id="view" width="960" height="540"></canvas><video id="monitor" muted playsinline hidden></video><div id="grid" hidden></div></div>
<div class="transport"><code id="tc"></code><div>${tool("back", "上一帧", "")}<button id="play" data-action="play">▶ 播放</button>${tool("next", "下一帧", "")}</div><code id="source"></code></div>
<div class="sources"><div id="angles"></div>${button("free", "自由观察")}${button("dual", "双屏")}${button("monitor", "成片监看")}</div>
<label class="sourceLine">源帧<input id="sourceSeek" type="range" min="0" step="1"></label></article>
<aside class="right"><nav><button data-panel="inspector">镜头</button><button data-panel="optics">摄影</button><button data-panel="body">人体</button><button data-panel="actor">表演</button><button data-panel="generation">生成</button></nav>
<div class="panelBody"><section id="inspector"><h3>片段属性</h3><div id="detail"></div></section>
<section id="optics"><h3>摄影机　·　场景共享</h3><div id="rig"></div>${button("layout", "构图目标")}</section>
<section id="body"><h3>ANNY　·　全片人体</h3>
<select id="bodyRole" aria-label="编辑人体"><option value="lead">主角</option><option value="partner">对话演员</option></select>
${button("frontView","正面")}${button("sideView","侧面")}
<div id="morphs"></div>
${button("bodyReset","恢复默认体型")}<small>身高单位为厘米，其余为相对值。修改影响全片预演及后续控制图。</small></section>
<section id="actor"><h3>表演　·　源帧姿态</h3><div id="layers"></div><div id="pose"></div>${button("key", "写入姿态")}${button("bvh", "导入 BVH")}${button("smpl", "SMPL-X 关节")}${button("reach", "右手目标")}${button("partner", "对话演员")}<div id="contact"></div></section>
<section id="generation"><h3>Wan　·　生成控制</h3><select id="guide"><option value="text">纯文本</option><option value="cinema">写实 · 人物参考 + 姿态深度</option><option value="both">VACE · 姿态 + 深度</option><option value="pose">VACE · 姿态动作</option><option value="depth">VACE · 深度运镜</option><option value="previs">预演视频重绘</option></select>
<div id="cast" hidden>
<img id="portrait" alt="角色参考" hidden>
${button("actorRef", "导入角色参考图")}<select id="castSelect" aria-label="工程主角"></select>
<label>角色与服装</label><textarea id="character" placeholder="全片复用的人物外观描述"></textarea>
<small>仅用姿态与深度引导构图，参考图用于全片人物外观。</small></div>
<div id="weights" hidden><label><span id="strengthLabel">控制强度</span><input required id="strength" type="number" min=".05" max="1.5" step=".05" value="1"></label>
<div id="mix"><label>姿态占比 <input id="balance" type="number" min="0" max="1" step=".05" value=".45"></label>
<label title="越低越贴近三维预演，1 为纯噪声起步">重绘幅度 <input id="redraw" type="number" min=".05" max="1" step=".05" value=".35"></label></div>
<small>按拍摄机位逐帧投影，含走位与跟拍</small>${button("guides", "导出控制包")}</div>
<label>种子 <input id="seed" type="number" min="0" max="2147483647" placeholder="随机"></label>
${button("wan", "生成当前镜头")}${button("jobs", "查询结果")}<select id="quality"><option value="draft">样片</option><option value="standard">标准</option><option value="production">正式</option></select><div id="jobs"></div>
<details id="takeInfo" hidden><summary>当前素材 · 生成记录</summary><p></p></details>
</section></div></aside>
</main>
<footer>
<div class="toolbar"><b>时间线</b><code id="total"></code><div class="toolset">${tool("undo", "撤销", "")}${tool("redo", "重做", "")}${tool("split", "在播放头切分", "")}${tool("left", "左移", "")}${tool("right", "右移", "")}${tool("remove", "移除片段", "")}</div>
<label>− <input id="zoom" aria-label="时间线缩放" type="range" min="100" max="600" value="100"> ＋</label>${button("render", "导出预演")}${button("csv", "镜头表")}</div>
<div class="editDesk"><div class="labels"><b>V1</b><div id="audioLabels"></div></div>
<div id="timeline"><div id="lane"><div id="ruler"></div><input id="seek" type="range" min="0" value="0" aria-label="播放头"><div id="track"></div><div id="audioLanes"></div><div id="playhead"></div></div></div></div>
<div class="statusLine"><output id="notice"></output><small>空格 播放　← → 逐帧　·　拖动标尺定位</small></div></footer>`;
setupWorkspace();
const defaults = Object.fromEntries(Object.entries(controls).map(([key,spec])=>[key,spec[3]??0]));
const role = () => $("bodyRole").value;
let previewBody;
const profile = (id) => ({...defaults,...p.bodies?.[id],...(previewBody?.id===id ? previewBody.values : {})});
const draw = stage($("view"), await loadHuman(), profile);
$("morphs").innerHTML=Object.entries(controls).map(([key,[name,min=-100,max=100]])=>
  `<label>${name}<input type="range" data-shape="${key}" min="${min}" max="${max}"><output></output></label>`
).join("");
function syncBody() {
  const values=profile(role());
  for(const input of $("morphs").querySelectorAll("input")) {
    input.disabled=!edit || busy;
    input.value=values[input.dataset.shape];
    input.nextElementSibling.value=input.value;
  }
}
$("bodyRole").onchange=syncBody;
$("morphs").oninput=({target})=>{
  if(!edit||busy) return;
  target.nextElementSibling.value=target.value;
  previewBody={id:role(),values:{[target.dataset.shape]:Number(target.value)}};
  try { update(); } finally { previewBody=null; }
};
$("morphs").onchange=({target})=>mutate(()=>{
  (p.bodies??={})[role()]={...profile(role()),[target.dataset.shape]:Number(target.value)};
});
$("guide").onchange = () => {
  const mode = $("guide").value;
  $("weights").hidden = mode === "text";
  $("mix").hidden = !["cinema", "both"].includes(mode);
  $("cast").hidden = mode !== "cinema";
  $("redraw").parentElement.hidden = mode !== "both";
  $("balance").value = mode === "cinema" ? "0.9" : "0.45";
  $("strengthLabel").textContent = mode === "previs" ? "重绘幅度" : "控制强度";
  $("strength").value = mode === "previs" ? "0.55" : mode === "cinema" ? "0.95" : "1";
  $("strength").max = mode === "previs" ? ".95" : "1.5";
};
let observing = false;
let dual = false,
  program = false,
  mediaKey = "",
  monitorGeneration = 0;
$("proof").onchange = () => update();
async function monitor(clip, source) {
  const element = $("monitor");
  const show = program && clip.take && !observing;
  $("screen").classList.toggle("dual", Boolean(dual && show));
  const job = p.assets?.[clip.take]?.job;
  const guidance = job?.guidance;
  const info = $("takeInfo");
  info.hidden = !job;
  if (job && info.dataset.take !== clip.take) {
    info.dataset.take = clip.take;
    info.querySelector("p").textContent = [
      job.snapshot?.model, job.preset, job.seed != null && "种子 " + job.seed,
      guidance && guidance.mode + " × " + guidance.strength,
      guidance?.reference && "参考图 " + (p.assets[guidance.reference]?.name || guidance.reference.slice(0, 8)),
      guidance?.pose_weight != null && "姿态占比 " + guidance.pose_weight,
      job.prompt,
    ].filter(Boolean).join(" · ");
  }
  $("proof").hidden = !(show && dual && guidance);
  for (const opt of $("proof").options) {
    opt.hidden =
      !!opt.value &&
      ![opt.value, "both", opt.value === "rgb" ? "previs" : "cinema"].includes(
        guidance?.mode,
      );
  }
  if ($("proof").selectedOptions[0]?.hidden) $("proof").value = "";
  showGuide(
    $("proof").hidden ? null : guidance,
    $("proof").value,
    Math.floor((source - (clip.origin ?? clip.start)) / 3),
    notice,
  );
  document
    .querySelector('[data-action="dual"]')
    .classList.toggle("on", dual && program);
  if (!show) {
    monitorGeneration++;
    element.pause();
    element.hidden = true;
    $("view").hidden = false;
    return;
  }
  if (mediaKey !== clip.take) {
    const request = ++monitorGeneration;
    mediaKey = clip.take;
    element.pause();
    if (element.src) URL.revokeObjectURL(element.src);
    element.removeAttribute("src");
    try {
      const blob = await media(clip.take);
      if (request !== monitorGeneration) {
        if (mediaKey === clip.take) mediaKey = "";
        return;
      }
      element.src = URL.createObjectURL(blob);
      return monitor(current().clip, current().source);
    } catch (e) {
      mediaKey = "";
      notice(e.message);
      return;
    }
  }
  if (!element.src) return;
  $("view").hidden = !dual;
  element.hidden = false;
  element.style.opacity = transition(clip, source);
  const t = (source - (clip.origin ?? clip.start)) / 24;
  if (!playing || Math.abs(element.currentTime - t) > 0.08)
    element.currentTime = Math.max(0, t);
  element.playbackRate = clip.speed;
  if (!playing) element.pause();
  else if (element.paused) element.play().catch(() => {});
}
function observe(enabled) {
  observing = enabled;
  draw.observe(enabled);
  document.querySelector("[data-action=free]").textContent = enabled
    ? "回到机位"
    : "自由观察";
}
function notice(s) {
  $("notice").textContent = s;
}
window.addEventListener("unhandledrejection", (e) => notice(e.reason.message));
function fields(names, values, prefix) {
  return names
    .map(
      (x, i) =>
        "<label>" +
        x +
        '<input type="number" step="0.05" id="' +
        prefix +
        i +
        '" value="' +
        Number(values[i].toFixed(3)) +
        '"></label>',
    )
    .join("");
}
function sync() {
  syncBody();
  $("save").disabled = !edit || !dirty || busy;
  $("status").textContent =
    (pid ? (edit ? "编辑" : "预览") + " · v" + rev : "未连接示例") +
    (dirty ? " · 未保存" : "");
  $("script").disabled = !edit;
  $("lock").innerHTML = edit
    ? candidate
      ? button("grant", "保存并移交") + button("deny", "拒绝")
      : button("release", "释放")
    : pid
      ? button("ask", "申请接管")
      : "";
}
function update() {
  const { clip, index, source } = current();
  monitor(clip, source);
  const residual = draw(scene(), source, clip.camera);
  $("contact").textContent =
    residual == null ? "" : "手部目标偏差 " + residual.toFixed(3) + " m";
  $("sourceSeek").max = Math.max(143, ...clips().map((c) => c.end - 1));
  $("sourceSeek").value = source;
  if (draw.warning) $("contact").textContent += " " + draw.warning;
  $("tc").textContent = time(frame);
  $("source").textContent = "源 " + time(source);
  $("shot").textContent =
    "SHOT " +
    String(index + 1).padStart(2, "0") +
    "  /  " +
    cameras[clip.camera];
  $("seek").value = frame;
  const ratio = frame / (1 + Number($("seek").max));
  $("playhead").style.left = ratio * 100 + "%";
  const pos = ratio * $("lane").clientWidth,
    timeline = $("timeline");
  if (
    playing &&
    (pos < timeline.scrollLeft ||
      pos > timeline.scrollLeft + timeline.clientWidth - 1)
  )
    timeline.scrollLeft = pos;
  document
    .querySelectorAll("#angles button")
    .forEach((b, i) =>
      b.classList.toggle("on", !observing && !program && i === clip.camera),
    );
  document
    .querySelector('[data-action="monitor"]')
    .classList.toggle("on", program && !dual);
  document
    .querySelector('[data-action="free"]')
    .classList.toggle("on", observing);
  $("play").textContent = playing ? "Ⅱ 暂停" : "▶ 播放";
  for (const el of document.querySelectorAll("[data-clip]"))
    el.classList.toggle("active", Number(el.dataset.clip) === index);
  if (playing) return;
  $("detail").innerHTML =
    '<select id="camera">' +
    cameras.map(option).join("") +
    "</select>" +
    fields(["入点", "出点"], [clip.start, clip.end], "cut") +
    '<label>播放速度<select id="speed"><option value="0.5">0.5 ×</option><option value="1">1 ×</option><option value="2">2 ×</option></select></label>';
  $("detail").innerHTML +=
    '<div><select id="scene">' +
    option("主场景", "") +
    Object.entries(p.scenes || {})
      .map(([key, s]) => option(s.name, esc(key)))
      .join("") +
    "</select>" +
    button("sceneCopy", "复制场景") +
    "</div>";
  $("rig").innerHTML = fields(
    ["X", "Y", "Z", "目标 X", "目标 Y", "目标 Z", "焦距 mm"],
    cameraAt(scene(), clip.camera, source),
    "r",
  );
  $("rig").innerHTML +=
    button("cameraKey", "机位关键帧") + button("unkey", "清除运镜");
  $("detail").innerHTML +=
    button("roll", "滚动切点") + button("check", "检查连续性");
  $("rig").innerHTML += button(
    "follow",
    scene().follow?.[clip.camera] ? "取消跟拍" : "跟拍演员",
  );
  $("detail").innerHTML +=
    fields(["淡入淡出帧"], [clip.fade || 0], "fade") +
    button("lockClip", clip.locked ? "解锁镜头" : "锁定镜头") +
    button("compare", "同步审片") +
    button("annotate", "帧批注");
  $("scene").value = clip.scene || "";
  $("camera").value = clip.camera;
  $("speed").value = clip.speed;
  $("view").style.opacity = transition(clip, source);
  $("rig").innerHTML += button(
    "lockRig",
    scene().cameraLocks?.[clip.camera] ? "解锁机位" : "锁定机位",
  );
  if (clip.notes?.[source])
    $("detail").insertAdjacentHTML(
      "beforeend",
      "<p>" + esc(clip.notes[source]) + "</p>",
    );
  const audio = tracks(p.sequences[seq]);
  $("assets").innerHTML =
    Object.entries(p.assets || {})
      .filter(([, a]) => a.kind === "video")
      .map(
        ([key, a]) =>
          button("watch" + key, "▶ " + esc(a.job ? shotName(a.job) : a.name)) +
          button("use" + key, clip.take === key ? "✓ 选用中" : "选用"),
      )
      .join("") +
    audio
      .map(
        (t, i) =>
          "<h4>" +
          esc(p.assets[t.key].name) +
          "</h4>" +
          fields(["偏移帧"], [t.offset], "audio" + (i ? i + "_" : "")) +
          fields(["增益"], [t.gain ?? 1], "gain" + i + "_") +
          button("mute" + i, t.muted ? "恢复" : "静音") +
          button("drop" + i, "移除"),
      )
      .join("");
  $("layers").innerHTML = (scene().motionLayers || [])
    .map(
      (l, i) =>
        "<h4>" +
        esc(l.name) +
        "</h4>" +
        fields(["起点", "权重"], [l.start, l.weight], "layer" + i + "_") +
        button(
          "region" + i,
          { all: "全身", upper: "上身", lower: "下身" }[l.region],
        ) +
        button("off" + i, l.muted ? "启用" : "停用") +
        button("deleteLayer" + i, "移除"),
    )
    .join("");
  $("pose").innerHTML = fields(
    ["位置 X", "低头 rad", "抬臂 rad"],
    Object.values(pose(scene().poses, source)),
    "p",
  );
}
let activeSounds = [],
  playbackGeneration = 0;
function stopSound() {
  playbackGeneration++;
  for (const { el, timer } of activeSounds) {
    clearTimeout(timer);
    el.pause();
    URL.revokeObjectURL(el.src);
  }
  activeSounds = [];
}
async function playSound(track) {
  if (track.muted) return;
  const generation = playbackGeneration,
    blob = await media(track.key);
  if (!playing || generation !== playbackGeneration) return;
  const el = new Audio(URL.createObjectURL(blob));
  el.volume = track.gain ?? 1;
  const at = (frame - track.offset) / 24;
  el.currentTime = Math.max(0, at);
  const timer = setTimeout(
    () => el.play().catch((e) => notice(e.message)),
    Math.max(0, -at * 1000),
  );
  activeSounds.push({ el, timer });
}
let shownActor = "";
function syncCast() {
  const key = p.actorRef || "";
  $("castSelect").innerHTML =
    option("选择全片主角", "") +
    Object.entries(p.assets || {})
      .filter(([, a]) => a.kind === "portrait")
      .map(([id, a]) => option(a.name, esc(id)))
      .join("");
  $("castSelect").value = key;
  $("character").value = p.assets?.[key]?.description || "";
  $("character").disabled = !key || !edit;
  if (shownActor === key) return;
  shownActor = key;
  const img = $("portrait");
  if (img.src) URL.revokeObjectURL(img.src);
  img.hidden = true;
  if (key && /^[0-9a-f]{64}$/.test(key))
    media(key)
      .then((blob) => {
        if (shownActor !== key) return;
        img.src = URL.createObjectURL(blob);
        img.hidden = false;
      })
      .catch(() => {
        if (shownActor === key) shownActor = "";
      });
}
function refresh() {
  stopSound();
  playing = false;
  if (dirty && pid) {
    try {
      sessionStorage.setItem(
        "film-draft:" + pid,
        JSON.stringify({ rev, data: p }),
      );
    } catch {
      notice("无法写入浏览器恢复副本，请保存工程");
    }
  }
  seq = Math.min(seq, p.sequences.length - 1);
  const n = duration(clips());
  frame = Math.max(0, Math.min(frame, n - 1));
  $("script").value = p.script;
  syncCast();
  $("variants").innerHTML = p.sequences
    .map((s, i) => option(s.name, i))
    .join("");
  $("variants").value = seq;
  $("shots").innerHTML = clips()
    .map(
      (c, i) =>
        '<button data-clip="' +
        i +
        '"><span class="thumb"></span><span class="meta"><b>' +
        String(i + 1).padStart(2, "0") +
        "　" +
        esc(c.title || cameras[c.camera]) +
        "</b><code>" +
        time(length(c)) +
        "　" +
        (c.take ? "TAKE" : "预演") +
        "</code></span></button>",
    )
    .join("");
  $("track").innerHTML = clips()
    .map(
      (c, i) =>
        '<button data-clip="' +
        i +
        '" class="m' +
        c.camera +
        '" style="flex:' +
        length(c) +
        ' 1 0"><span class="thumb"></span><b>' +
        String(i + 1).padStart(2, "0") +
        "　" +
        esc(c.title || cameras[c.camera]) +
        (c.speed !== 1 ? "　" + c.speed + "×" : "") +
        (c.locked ? "　锁定" : "") +
        "</b></button>",
    )
    .join("");
  populate(p, clips(), tracks(p.sequences[seq]), n, draw);
  for (const [i, el] of [...$("track").children].slice(0, -1).entries()) {
    const grip = document.createElement("span");
    grip.className = "cut";
    grip.title = "拖动滚动切点";
    el.append(grip);
    grip.onclick = (e) => e.stopPropagation();
    grip.onpointerdown = (e) => {
      if (!edit || busy) return;
      playing = false;
      stopSound();
      grip.setPointerCapture(e.pointerId);
      const before = clips(),
        split = duration(before.slice(0, i + 1));
      const delta = (event) =>
        Math.round(((event.clientX - e.clientX) * n) / $("track").clientWidth);
      grip.onpointermove = (event) => {
        if (!grip.hasPointerCapture(e.pointerId)) return;
        const move = delta(event);
        $("lane").style.setProperty("--trim", (100 * (split + move)) / n + "%");
        notice(
          "切点 " +
            time(split + move) +
            "　" +
            (move > 0 ? "+" : "") +
            move +
            " 帧",
        );
      };
      grip.onpointercancel = () => $("lane").style.removeProperty("--trim");
      grip.onpointerup = (event) => {
        grip.onpointercancel();
        const move = delta(event);
        if (!move || before !== clips()) return;
        try {
          mutate(() => {
            roll(before, i, move);
            frame = split + move;
          });
        } catch (error) {
          notice(error.message);
        }
      };
    };
  }
  $("angles").innerHTML = cameras
    .map((x, i) => button("cam" + i, "0" + (i + 1) + "　" + x))
    .join("");
  $("seek").max = n - 1;
  $("total").textContent = n + " 帧  /  " + time(n);
  sync();
  update();
}
function mutate(fn) {
  if (!edit || busy) {
    refresh();
    throw Error("请先创建或取得工程编辑权");
  }
  const prev = structuredClone(p),
    originalSeq = seq,
    originalFrame = frame;
  try {
    fn();
    validate(p);
    for (const old of prev.sequences) {
      const next = p.sequences.find((s) => s.id === old.id);
      if (!next) continue;
      for (const [i, c] of old.clips.entries()) {
        if (!c.locked) continue;
        const j = next.clips.findIndex((k) => k.id === c.id);
        if (
          j < 0 ||
          duration(old.clips.slice(0, i)) !==
            duration(next.clips.slice(0, j)) ||
          ["camera", "start", "end", "speed", "take"].some(
            (k) => c[k] !== next.clips[j][k],
          )
        )
          throw Error("请先解锁受影响的镜头");
      }
    }
  } catch (e) {
    p = prev;
    seq = originalSeq;
    frame = originalFrame;
    refresh();
    throw e;
  }
  undo.push(prev);
  if (undo.length > 80) undo.shift();
  redo = [];
  dirty = true;
  refresh();
}
async function api(path = "", body) {
  const res = await fetch("/api/film" + path, {
    method: body ? "POST" : "GET",
    headers: {
      "Content-Type": "application/json",
      "X-Film-Token": sessionStorage.filmToken || "",
    },
    body: body && JSON.stringify(body),
  });
  if (!res.ok) throw Error((await res.json()).detail || res.statusText);
  return res.json();
}
async function list() {
  $("library").innerHTML =
    option("打开工程…", "") +
    (await api()).map((x) => option(x.name, x.id)).join("");
  $("library").value = pid;
}
async function call(action) {
  const target = pid;
  const body = { session, rev, epoch, candidate };
  if (action === "save") {
    pendingSave ??= { key: id(), data: structuredClone(p) };
    Object.assign(body, pendingSave);
  }
  const r = await api("/" + target + "/" + action, body);
  if (target !== pid) return;
  if (action === "poll" && (busy || r.epoch < epoch || r.rev < rev)) return;
  if (action === "save") {
    dirty = JSON.stringify(p) !== JSON.stringify(pendingSave.data);
    if (!dirty) sessionStorage.removeItem("film-draft:" + pid);
    pendingSave = null;
  }
  edit = r.edit;
  epoch = r.epoch;
  candidate = r.pending ? r.candidate : "";
  if (action === "save") rev = r.rev;
  else if (r.data && !dirty) {
    p = validate(r.data);
    rev = r.rev;
    undo = [];
    redo = [];
    refresh();
  }
  if (r.free && action === "ask") return call("open");
  sync();
}
async function open(next) {
  if (dirty && !confirm("放弃当前未保存修改？")) {
    $("library").value = pid;
    return;
  }
  if (edit) await call("release");
  pid = next;
  seq = frame = rev = epoch = 0;
  edit = dirty = false;
  candidate = "";
  pendingSave = null;
  $("jobs").replaceChildren();
  p = sample();
  refresh();
  if (pid) await call("open");
  const draft = pid && sessionStorage.getItem("film-draft:" + pid);
  if (draft && confirm("检测到同一标签页的未保存草稿，另存为新工程？")) {
    const data = validate(JSON.parse(draft).data);
    sessionStorage.removeItem("film-draft:" + pid);
    await create(data);
  }
  await list();
}
async function create(data) {
  const name = prompt("工程名称", data.name);
  if (!name) return;
  const result = await api("", { session, data: { ...validate(data), name } });
  await open(result.id);
}
async function exclusive(fn) {
  if (busy) return;
  busy = true;
  try {
    await fn();
  } finally {
    busy = false;
    sync();
  }
}
function download(data, name) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(data);
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 30000);
}
function play() {
  stopSound();
  playing = !playing;
  if (!playing) return update();
  if (frame === duration(clips()) - 1) frame = 0;
  tracks(p.sequences[seq]).forEach(playSound);
  const start = performance.now() - (frame * 1000) / 24;
  function tick() {
    if (!playing) return;
    frame = Math.floor(((performance.now() - start) * 24) / 1000);
    if (frame >= duration(clips())) {
      stopSound();
      playing = false;
      frame = duration(clips()) - 1;
    }
    update();
    if (playing) requestAnimationFrame(tick);
  }
  tick();
}
async function put(path, body) {
  const r = await fetch("/api/film/" + pid + "/" + path, {
    method: "PUT",
    body,
    headers: { ...token(), session, epoch: String(epoch) },
  });
  if (!r.ok) throw Error((await r.json()).detail);
  return r;
}
async function render(final) {
  program = false;
  $("monitor").pause();
  $("monitor").hidden = true;
  $("view").hidden = false;
  observe(false);
  stopSound();
  playing = false;
  const n = duration(clips());
  const timer = setInterval(
    () => call("poll").catch((e) => notice(e.message)),
    10000,
  );
  try {
    const payload = await encode(
      structuredClone(p),
      seq,
      final,
      draw,
      $("view"),
      notice,
    );
    download(
      await (await put("export/" + n, payload)).blob(),
      final ? "film.mp4" : "preview.mp4",
    );
    notice("完成 " + n + " 帧");
  } finally {
    clearInterval(timer);
    refresh();
  }
}
async function captureGuide(clip, mode) {
  playing = false;
  stopSound();
  const timer = setInterval(
    () => call("poll").catch((e) => notice(e.message)),
    10000,
  );
  try {
    return await renderControls(
      draw,
      structuredClone(scene()),
      structuredClone(clip),
      mode,
      (i, n) => notice("采样控制图 " + i + " / " + n),
    );
  } finally {
    clearInterval(timer);
    refresh();
  }
}
function shotName(job) {
  const c = job.snapshot.sequence?.clips[job.snapshot.index];
  return (
    (c?.title || cameras[c?.camera] || "Wan") +
    " · " +
    ({
      cinema: "写实",
      both: "双控",
      depth: "深度",
      pose: "动作",
      previs: "重绘",
    }[job.guidance?.mode] || "文生视频")
  );
}
async function jobs() {
  const target = pid,
    results = await api("/" + pid + "/jobs");
  if (target !== pid) return;
  $("jobs").replaceChildren();
  for (const job of results) {
    const b = document.createElement("button");
    b.dataset.state = job.state;
    b.dataset.key = job.key;
    b.textContent =
      (job.kind === "wan" ? shotName(job) : "导演提案") +
      "　" +
      ({ running: "生成中", done: "已完成", failed: "失败", unknown: "待核实" }[
        job.state
      ] || job.state);
    b.title = job.prompt;
    b.onclick = async () => {
      if (target !== pid) return;
      if (job.state !== "done") {
        if (
          job.state === "failed" &&
          edit &&
          confirm((job.result || "任务失败") + "\n重新提交该镜头？")
        ) {
          await api("/" + pid + "/jobs", { ...job, session, epoch, key: id() });
          return jobs();
        }
        return notice(job.result || "执行中，请稍后查询");
      }
      if (job.kind === "wan") {
        const c = current().clip;
        if (
          job.snapshot.sequence?.clips[job.snapshot.index]?.id !== c.id ||
          job.snapshot.rev !== rev
        )
          notice("候选来自另一镜头或版本，选用前请审片");
        mutate(() => {
          p.assets ??= {};
          p.assets[job.result] = { name: b.textContent, kind: "video", job };
          if (job.guidance)
            p.assets[job.guidance.asset] = {
              kind: "control",
              name: job.guidance.mode,
            };
        });
      } else {
        const order = JSON.parse(
          job.result.replace(/^```(?:json)?|```$/g, "").trim(),
        );
        const base = job.snapshot.sequence;
        if (JSON.stringify(p.sequences[seq]) !== JSON.stringify(base))
          throw Error("剪辑已变化，请回到原版本");
        if (job.snapshot.mode === "aiBoard" && p.script !== job.snapshot.script)
          throw Error("剧本已改变，请重新生成分镜");
        const proposal =
          job.snapshot.mode === "aiBoard"
            ? storyboard(job.snapshot.script, order)
            : job.snapshot.mode === "opening"
              ? openingCut(base, order)
              : directorCut(base, order);
        const describe = (s) =>
          s.clips
            .map((c) => cameras[c.camera] + " " + length(c) + "帧")
            .join(" → ");
        if (
          !confirm(
            "原版 " +
              describe(base) +
              "\n提案 " +
              describe(proposal) +
              (job.snapshot.mode === "aiBoard"
                ? "\n按剧本另建分镜序列？"
                : "\n锁定镜头与最后一镜保持原位。另建序列？"),
          )
        )
          return;
        mutate(() => {
          seq = p.sequences.push(proposal) - 1;
          frame = 0;
        });
      }
    };
    $("jobs").append(b);
  }
}
async function action(a) {
  if (a === "frontView" || a === "sideView") {
    playing=false;
    stopSound();
    draw.inspect(role(),a==="sideView");
    observe(true);
    update();
    return;
  }
  if (a === "bodyReset") return mutate(()=>{ if(p.bodies) delete p.bodies[role()]; });
  if (a === "fit") return $("app").classList.toggle("wide");
  if (a === "guidesOverlay") {
    $("grid").hidden = !$("grid").hidden;
    document
      .querySelector('[data-action="guidesOverlay"]')
      .classList.toggle("on", !$("grid").hidden);
    return;
  }
  const { clip, index, source } = current(),
    cs = clips();
  if (a === "monitor" || a === "dual") {
    if (a === "dual" && !clip.take) throw Error("先为当前镜头选用素材");
    program = !program || dual !== (a === "dual");
    dual = program && a === "dual";
    observe(false);
    update();
    notice(
      dual
        ? "左侧为源帧预演，右侧为选用素材"
        : program
          ? "成片监看 · 未选素材处显示预演"
          : "场景预演",
    );
    return;
  }
  if (a === "board" || a === "aiBoard") {
    if (!edit) throw Error("请先取得编辑权");
    const board = storyboard(p.script);
    if (a === "board") {
      if (
        confirm(
          "按剧本每行一镜创建 " +
            board.clips.length +
            " 个镜头？可在行末使用 |秒数",
        )
      )
        mutate(() => {
          seq = p.sequences.push(board) - 1;
          frame = 0;
        });
      return;
    }
    if (!confirm("将剧本发送给本地文本模型选择景别？")) return;
    await api("/" + pid + "/jobs", {
      session,
      epoch,
      key: id(),
      kind: "director",
      prompt:
        "Assign one camera per line of script. Camera IDs: 1 wide shot, 2 face closeup, 3 ring insert. Return an array of " +
        board.clips.length +
        " integers. Script: " +
        JSON.stringify(board.clips.map((c) => c.title)),
      snapshot: {
        mode: "aiBoard",
        sequence: p.sequences[seq],
        rev,
        script: p.script,
      },
    });
    return jobs();
  }
  if (a === "free") {
    observe(!observing);
    update();
    return;
  }
  if (a === "compare") {
    if (!clip.take) throw Error("先为镜头选用视频");
    observe(false);
    playing = false;
    stopSound();
    const v = await video(clip.take),
      dialog = document.createElement("dialog");
    const preview = document.createElement("canvas"),
      scrub = document.createElement("input"),
      close = document.createElement("button");
    preview.width = 960;
    preview.height = 540;
    scrub.type = "range";
    scrub.min = clip.start;
    scrub.max = clip.end - 1;
    scrub.value = source;
    scrub.style.width = "80%";
    dialog.style.background = "#191d21";
    v.controls = false;
    v.style.width = preview.style.width = "40vw";
    const show = () => {
      const f = +scrub.value;
      draw(scene(), f, clip.camera);
      preview.getContext("2d").drawImage($("view"), 0, 0);
      v.currentTime = (f - (clip.origin ?? clip.start)) / 24;
      close.textContent = "源帧 " + f + " · 完成";
    };
    dialog.append(preview, v, document.createElement("br"), scrub, close);
    scrub.oninput = show;
    close.onclick = () => dialog.close();
    dialog.onclose = () => {
      v.pause();
      URL.revokeObjectURL(v.src);
      dialog.remove();
      refresh();
    };
    document.body.append(dialog);
    dialog.showModal();
    show();
    return;
  }
  if (a === "check")
    return notice(continuity(p, cs).join(" / ") || "未发现跳切或越轴");
  if (a === "bvh" || a === "smpl") {
    const file = await chooseFile(a === "smpl" ? ".json" : ".bvh");
    if (!file) return;
    if (file.size > 8000000) throw Error("动作文件过大");
    const { importMotion, importSmplJoints } = await import("./motion");
    const poses = (a === "smpl" ? importSmplJoints : importMotion)(await file.text());
    if (
      clip !== current().clip ||
      !confirm(
        "加入 " +
          poses.length +
          (a === "smpl" ? " 帧关节动作层？位移单位为米。" : " 帧动作层？将按腿长缩放位移，映射头部和四肢。"),
      )
    )
      return;
    return mutate(() => {
      (scene().motionLayers ??= []).push({
        name: file.name,
        start: source,
        weight: 1,
        region: "all",
        frames: poses,
      });
    });
  }
  if (a === "play") return play();
  if (a === "next" || a === "back") {
    frame += a === "next" ? 1 : -1;
    return refresh();
  }
  if (a === "blank") {
    const project = sample("未命名影片");
    project.script = "";
    project.sequences = [
      { name: "主序列", clips: [{ camera: 0, start: 0, end: 144, speed: 1 }] },
    ];
    project.poses = [{ frame: 0, x: 0, head: 0, arm: 0 }];
    return exclusive(() => create(project));
  }
  if (a === "new" || a === "fork")
    return exclusive(() => create(a === "new" ? sample() : structuredClone(p)));
  if (a === "token") {
    sessionStorage.filmToken = prompt("SSUI_FILM_TOKEN") || "";
    return list();
  }
  if (a === "export")
    return download(await pack(structuredClone(p)), "film.ssfilm.zip");
  if (a === "csv")
    return download(
      new Blob([
        "\ufeff镜号,机位,源入,源出,成片入,成片出\n" +
          cs
            .map((c, i) =>
              [
                i + 1,
                cameras[c.camera],
                c.start,
                c.end,
                duration(cs.slice(0, i)),
                duration(cs.slice(0, i + 1)),
              ].join(","),
            )
            .join("\n"),
      ]),
      "shots.csv",
    );
  if (
    ["render", "final", "take", "audio", "director", "opening", "wan"].includes(
      a,
    ) &&
    !edit
  )
    throw Error("请先取得编辑权");
  if (a === "render" || a === "final")
    return exclusive(() => render(a === "final"));
  if (a === "jobs") return jobs();
  if (a === "actorRef") {
    if (!edit) throw Error("请先取得编辑权");
    const project = pid;
    const file = await chooseFile("image/png,image/jpeg,image/webp");
    if (!file || project !== pid) return;
    if (file.size > 16 * 1024 * 1024) throw Error("参考图不能超过 16 MiB");
    const bitmap = await createImageBitmap(file);
    const pixels = bitmap.width * bitmap.height;
    bitmap.close();
    if (pixels > 16000000) throw Error("参考图不能超过 1600 万像素");
    if (project !== pid) return;
    const { asset } = await (await put("media", file)).json();
    if (project !== pid) return;
    mutate(() => {
      p.assets ??= {};
      p.assets[asset] ??= {
        name: file.name,
        kind: "portrait",
        description: "",
      };
      p.actorRef = asset;
    });
    return;
  }
  if (a === "guides")
    return exclusive(async () => {
      const payload = await captureGuide(clip, $("guide").value);
      download(payload, "wan-controls.zip");
    });
  if (a === "wan" || a === "director" || a === "opening") {
    const mode = a === "wan" ? $("guide").value : "text";
    const target = pid;
    const caps = await api("/capabilities");
    if (target !== pid || clip !== current().clip) return;
    if (mode !== "text" && !caps.inputs.includes(mode))
      throw Error("主机未启用所选控制方式，请检查 Wan 1.3B 和 VACE 模型目录");
    const reference = mode === "cinema" ? p.actorRef : undefined;
    if (mode === "cinema" && !reference) throw Error("请先选择全片主角参考图");
    const text = prompt(
      a === "wan"
        ? (["pose", "depth", "both", "cinema"].includes(mode)
            ? "Wan 2.1 VACE 1.3B"
            : caps.model) +
            (mode === "text"
              ? " · 仅文本，不传入预演"
              : " · 逐帧控制 " + mode + "，请输入场景与人物描述")
        : a === "opening"
          ? "输入开场要求。模型选择一个镜头前移，保留其余顺序与结尾"
          : "发送以下内容和当前镜头表给本地文本模型",
      a === "wan" ? clip.title || p.script : p.script,
    );
    if (!text) return;
    const sequence = p.sequences[seq];
    const instruction =
      a === "wan"
        ? [p.assets?.[reference]?.description, text].filter(Boolean).join(" ")
        : a === "opening"
          ? text
          : text +
            "。按叙事重排以下镜头，仅输出从 1 开始的镜号 JSON 数组，最后一镜保持结尾。" +
            JSON.stringify(
              sequence.clips.map((c, i) => [
                i + 1,
                c.title || cameras[c.camera],
                length(c),
                !!c.locked,
              ]),
            );
    const seed =
      a === "wan" && caps.draft && $("seed").value !== ""
        ? Number($("seed").value)
        : undefined;
    if (seed !== undefined && !$("seed").checkValidity())
      throw Error("请输入有效整数种子");
    const preset = $("quality").value;
    let guidance;
    if (mode !== "text") {
      if (
        !$("strength").checkValidity() ||
        (["cinema", "both"].includes(mode) &&
          (!$("balance").value || !$("balance").checkValidity())) ||
        (mode === "both" &&
          (!$("redraw").value || !$("redraw").checkValidity()))
      )
        throw Error("请检查控制参数");
      const strength = Number($("strength").value),
        pose_weight = Number($("balance").value);
      await exclusive(async () => {
        const payload = await captureGuide(clip, mode);
        if (target !== pid || current().clip !== clip)
          throw Error("镜头已切换");
        const { asset } = await (await put("media", payload)).json();
        guidance = {
          mode,
          asset,
          strength,
          pose_weight,
          reference,
          redraw: mode === "cinema" ? 1 : Number($("redraw").value),
        };
      });
      if (!guidance || target !== pid || current().clip !== clip) return;
    }
    await api("/" + pid + "/jobs", {
      session,
      epoch,
      guidance,
      seed,
      kind: a === "opening" ? "director" : a,
      key: id(),
      prompt: instruction,
      preset,
      snapshot: {
        mode: a,
        sequence: structuredClone(sequence),
        rev,
        index,
        model:
          a === "wan"
            ? guidance && mode !== "previs"
              ? "Wan 2.1 VACE 1.3B"
              : caps.model
            : "local LLM",
        rig: cameraAt(scene(), clip.camera, source),
        bodies: p.bodies,
        poses: scene().poses,
        keys: scene().cameraKeys?.[clip.camera],
      },
    });
    return jobs();
  }
  if (a === "take" || a === "audio") {
    const target = pid,
      s = seq,
      file = await chooseFile(a === "take" ? "video/*" : "audio/*");
    if (!file || target !== pid) return;
    const { asset } = await (await put("media", file)).json();
    if (target !== pid || seq !== s) throw Error("工程或序列已切换");
    mutate(() => {
      p.assets ??= {};
      p.assets[asset] = {
        name: file.name,
        kind: a === "take" ? "video" : "audio",
      };
      if (a === "audio") {
        const s = p.sequences[seq],
          track = { key: asset, offset: 0 };
        if (!s.audio) s.audio = track;
        else (s.layers ??= []).push(track);
      }
    });
    return;
  }
  if (a.startsWith("watch")) {
    const v = await video(a.slice(5)),
      dialog = document.createElement("dialog");
    v.style.maxWidth = "70vw";
    dialog.append(v);
    document.body.append(dialog);
    dialog.onclick = (e) => {
      if (e.target === dialog) dialog.close();
    };
    dialog.onclose = () => {
      v.pause();
      URL.revokeObjectURL(v.src);
      dialog.remove();
    };
    dialog.showModal();
    return;
  }
  if (a.startsWith("use")) {
    const key = a.slice(3),
      v = await video(key);
    URL.revokeObjectURL(v.src);
    if (current().clip !== clip || v.duration < (clip.end - clip.start) / 24)
      throw Error("镜头已改变或素材长度不足");
    mutate(() => {
      clip.take = key;
      clip.origin = clip.start;
    });
    return;
  }
  if (a === "import") {
    const file = await chooseFile(".zip");
    if (!file) return;
    const { project, blobs } = await unpack(file);
    const old = pid;
    await create(project);
    if (old === pid || !edit) return;
    for (const [key, blob] of blobs)
      if ((await (await put("media", blob)).json()).asset !== key)
        throw Error("素材校验失败");
    refresh();
    return;
  }
  if (["save", "grant", "ask", "deny", "release"].includes(a))
    return exclusive(async () => {
      if (["grant", "release"].includes(a) && dirty) await call("save");
      if (["grant", "release"].includes(a) && dirty)
        throw Error("仍有未保存修改");
      await call(a);
    });
  if (a === "undo" || a === "redo") {
    if (!edit || busy) return;
    const [from, to] = a === "undo" ? [undo, redo] : [redo, undo];
    if (from.length) {
      to.push(p);
      p = from.pop();
      dirty = true;
      refresh();
    }
    return;
  }
  mutate(() => {
    if (a === "reach") {
      const value = prompt(
        "当前镜头源区间内的右手目标 X,Y,Z（米），留空移除",
        "0.35,1.1,0.35",
      );
      if (value === null) return;
      if (!value.trim()) {
        delete scene().reach;
        return;
      }
      const xyz = value.split(",").map(Number);
      if (xyz.length !== 3 || !xyz.every(Number.isFinite))
        throw Error("请填写三个坐标");
      scene().reach = { start: clip.start, end: clip.end, xyz };
    }
    if (a === "sceneCopy") {
      const name = prompt(
        "为当前片段创建独立场景",
        "场景 " + (Object.keys(p.scenes || {}).length + 2),
      );
      if (name) {
        const key = id(),
          copy = { name };
        for (const field of [
          "poses",
          "rigs",
          "follow",
          "targets",
          "cameraLocks",
          "partner",
          "reach",
          "cameraKeys",
          "motionLayers",
        ])
          if (scene()[field] !== undefined)
            copy[field] = structuredClone(scene()[field]);
        (p.scenes ??= {})[key] = copy;
        clip.scene = key;
      }
    }
    const layerAction = a.match(/^(region|off|deleteLayer)(\d+)$/);
    if (layerAction) {
      const list = scene().motionLayers,
        i = +layerAction[2],
        l = list[i];
      if (layerAction[1] === "region")
        l.region = { all: "upper", upper: "lower", lower: "all" }[l.region];
      else if (layerAction[1] === "off") l.muted = !l.muted;
      else list.splice(i, 1);
    }
    if (a === "lockRig") {
      scene().cameraLocks ??= {};
      scene().cameraLocks[clip.camera] = !scene().cameraLocks[clip.camera];
    }
    if (
      scene().cameraLocks?.[clip.camera] &&
      ["follow", "cameraKey", "unkey"].includes(a)
    )
      throw Error("请先解锁机位");
    if (a === "roll")
      roll(cs, index, Number(prompt("移动切点（成片帧数）", "1")));
    if (a === "cameraKey")
      setRig(clip.camera, source, cameraAt(scene(), clip.camera, source));
    if (a === "unkey" && scene().cameraKeys)
      delete scene().cameraKeys[clip.camera];
    if (a === "follow") {
      scene().follow ??= {};
      scene().follow[clip.camera] = !scene().follow[clip.camera];
    }
    if (a.startsWith("mute") || a.startsWith("drop")) {
      const s = p.sequences[seq],
        all = tracks(s),
        i = Number(a.slice(4));
      if (a.startsWith("mute")) all[i].muted = !all[i].muted;
      else {
        all.splice(i, 1);
        s.audio = all.shift();
        s.layers = all;
      }
    }
    if (a === "lockClip") clip.locked = !clip.locked;
    if (a === "annotate") {
      const text = prompt(
        "源帧 " + source + " 的批注",
        clip.notes?.[source] || "",
      );
      if (text !== null) (clip.notes ??= {})[source] = text;
    }
    if (a === "partner") {
      const v = prompt("第二位演员 X,Z（留空移除）", "1.4,-0.5");
      if (v !== null) {
        const coords = v.split(",").map(Number);
        if (!v) delete scene().partner;
        else if (coords.length === 2 && coords.every(Number.isFinite))
          scene().partner = coords;
        else throw Error("坐标无效");
      }
    }
    if (a === "layout") {
      const v = prompt(
        "主体位置 X,Y 及高度占比，范围 0 到 1，留空取消",
        "0.33,0.5,0.7",
      );
      if (v !== null) {
        const coords = v.split(",").map(Number);
        scene().targets ??= {};
        if (!v) delete scene().targets[clip.camera];
        else if (coords.length === 3 && coords.every((x) => x > 0 && x < 1))
          scene().targets[clip.camera] = coords;
        else throw Error("构图参数无效");
      }
    }
    if (a.startsWith("cam")) clip.camera = Number(a.slice(-1));
    if (a === "copy") {
      const s = structuredClone(p.sequences[seq]);
      s.name += " 副本";
      seq = p.sequences.push(s) - 1;
      frame = 0;
    }
    if (a === "add") {
      frame = duration(cs);
      cs.push({ ...clip });
    }
    if (a === "remove" && cs.length > 1) cs.splice(index, 1);
    if (a === "split") {
      if (
        source === clip.start ||
        ((frame - duration(cs.slice(0, index))) * clip.speed) % 1
      )
        throw Error("请选择片段内部完整源帧切点");
      cs.splice(index + 1, 0, { ...clip, start: source });
      clip.end = source;
    }
    if (a === "left" || a === "right") {
      const to = index + (a === "left" ? -1 : 1);
      if (cs[to]) {
        cs.splice(index, 1);
        cs.splice(to, 0, clip);
        frame = duration(cs.slice(0, to));
      }
    }
    if (a === "key") {
      scene().poses = scene().poses.filter((k) => k.frame !== source);
      scene().poses.push({
        frame: source,
        x: +$("p0").value,
        head: +$("p1").value,
        arm: +$("p2").value,
      });
      scene().poses.sort((a, b) => a.frame - b.frame);
    }
  });
}
document.onclick = async (e) => {
  const el = e.target.closest("button") || e.target;
  if (el.dataset.clip) {
    frame = duration(clips().slice(0, +el.dataset.clip));
    refresh();
  }
  if (el.dataset.action) {
    notice("");
    await action(el.dataset.action);
  }
};
$("seek").oninput = (e) => {
  stopSound();
  playing = false;
  frame = +e.target.value;
  update();
};
$("sourceSeek").oninput = (e) => {
  stopSound();
  playing = false;
  const f = +e.target.value,
    c = current().clip;
  const error = draw(scene(), f, c.camera);
  $("contact").textContent =
    error == null ? "" : "手部目标偏差 " + error.toFixed(3) + " m";
  $("source").textContent = "场景 " + time(f);
  $("shot").textContent = "场景监看 · " + cameras[c.camera];
  const offset = clips().findIndex((x) => x === c);
  if (f >= c.start && f < c.end) {
    frame =
      duration(clips().slice(0, offset)) + Math.floor((f - c.start) / c.speed);
    update();
  } else notice("当前源帧在片段外，仅供监看。编辑将作用于剪辑播放头");
};
function setRig(i, frame, rig) {
  scene().cameraKeys ??= {};
  const keys = scene().cameraKeys[i] || [];
  scene().cameraKeys[i] = [
    ...keys.filter((k) => k.frame !== frame),
    { frame, rig: [...rig] },
  ].sort((a, b) => a.frame - b.frame);
}
document.onchange = async (e) => {
  const { id: k, value: v } = e.target;
  if (k === "castSelect") return mutate(() => (p.actorRef = v));
  if (k === "character" && p.actorRef)
    return mutate(() => (p.assets[p.actorRef].description = v));
  if (k === "scene")
    return mutate(() => {
      current().clip.scene = v || undefined;
    });
  const layer = k.match(/^layer(\d+)_(\d)$/);
  if (layer)
    return mutate(() => {
      const l = scene().motionLayers[+layer[1]];
      if (layer[2] === "0") l.start = Math.max(0, Math.round(+v));
      else l.weight = Math.min(1, Math.max(0, +v));
    });
  if (k === "library") return exclusive(() => open(v));
  if (k === "variants") {
    seq = +v;
    frame = 0;
    return refresh();
  }
  if (k === "fade0")
    return mutate(() => {
      current().clip.fade = Math.max(0, Math.round(+v));
    });
  const match = k.match(/^(audio|gain)(?:(\d+)_)?0$/);
  if (match)
    return mutate(() => {
      const track = tracks(p.sequences[seq])[Number(match[2] || 0)];
      if (match[1] === "audio") track.offset = Math.round(+v);
      else track.gain = Math.min(1, Math.max(0, +v));
    });
  if (
    !["script", "camera", "speed", "cut0", "cut1"].includes(k) &&
    !/^r\d$/.test(k)
  )
    return;
  mutate(() => {
    const c = current().clip;
    if (k === "script") p.script = v;
    else if (k.startsWith("r")) {
      if (scene().cameraLocks?.[c.camera]) throw Error("请先解锁机位");
      const f = current().source,
        rig = [...cameraAt(scene(), c.camera, f)];
      rig[+k[1]] = k === "r6" ? Math.max(1, +v) : +v;
      if (scene().cameraKeys?.[c.camera]?.length) setRig(c.camera, f, rig);
      else scene().rigs[c.camera] = rig;
    } else c[{ cut0: "start", cut1: "end" }[k] || k] = +v;
  });
};
document.onkeydown = (e) => {
  if (/INPUT|TEXTAREA|SELECT/.test(e.target.tagName)) return;
  const a = { Space: "play", ArrowLeft: "back", ArrowRight: "next" }[e.code];
  if (a) {
    e.preventDefault();
    action(a);
  }
};
window.onbeforeunload = (e) => {
  if (dirty) {
    e.preventDefault();
    e.returnValue = true;
  }
};
window.addEventListener("pagehide", () => {
  if (edit && pid && !dirty)
    fetch("/api/film/" + pid + "/release", {
      method: "POST",
      keepalive: true,
      headers: { ...token(), "Content-Type": "application/json" },
      body: JSON.stringify({ session, epoch }),
    }).catch(() => {});
});
setInterval(() => {
  if (pid && !busy)
    call("poll").catch((e) => notice("连接异常 · " + e.message));
}, 7000);
refresh();
list().catch((e) => notice(e.message));
