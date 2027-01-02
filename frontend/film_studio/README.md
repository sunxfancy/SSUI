# SSUI Film Studio

这是可运行的影视预演与剪辑工作区，使用独立的 Vite 入口和 SSUI 主机上的工程库。完整设计见[实施计划](../../doc/designs/FilmStudio-ImplementationPlan.md)。

## 运行

1. 在完成基础环境安装的 SSUI 仓库根目录执行 `yarn build:film`，然后重启 SSUI 主机。桌面端使用新版本导航栏里的 Film Studio 按钮。浏览器访问 [本机工作区](http://localhost:7422/film_studio/)，端口随服务设置调整。
2. 前端热更新可使用 `yarn dev:film`，开发代理默认连接本机 7422。工程库需要主机服务，预演不需要模型。浏览器需支持 WebGL 2。
3. 默认只允许回环地址访问工程接口。受信任网络中的远程设备需要主机配置 `SSUI_FILM_TOKEN`，并在页面左栏设置主机访问码。访问码保存在当前标签页。所有持有该访问码的人共享工程库和生成能力。此设置只作用于 Film Studio 接口，不能替代 SSUI 整体的网络隔离和访问控制。
4. 默认数据目录为主机仓库的 `output/film`，可用 `SSUI_FILM_ROOT` 改为持久化目录。工程版本、编辑会话与任务保存在 SQLite，素材按内容存放。迁移时使用工程包，未被加入工程的任务结果需要单独保留。

## 操作示例

- 选择“示例工程”，命名后保存。点击第 3 张分镜查看 72 帧处的戒指特写。切换“提前揭示”可从特写开始播放。空格播放或暂停，方向键逐帧。切换前先保存修改。
- 右侧编辑机位参数。在起始帧点击“机位关键帧”，移动到另一源帧后调整数值即可插值。机位和姿态由同一工程的剪辑版本共享。右手目标使用世界坐标，超出臂长时显示距离偏差。
- 第二个浏览器打开同一工程，选择“申请接管”。首端保存并移交，或拒绝。服务端每 45 秒到期，前端每 7 秒续期。未正常关闭时等待编辑锁失效再申请。
- 将某个镜头设为半速后导出预演 MP4。导入视频并为每个片段选用素材，全部时长满足后导出成片。声音偏移以帧为单位，正数延后，负数提前。成片从选用的视频取画面，声音来自独立配乐轨。
- 用“逐行拆镜”将每行“镜头描述|秒数”转换成分镜。AI 分镜要求模型为每行选择一个机位。AI 重剪和选开场会校验片段顺序和锁定范围，确认后新增序列，支持撤销。
- 可复制场景、添加对手演员、切换自由观察视角，导入 Motion 输出的 BVH。映射要求 Hips、Neck、Head 及左右臂、前臂、手、大腿、小腿、脚使用对应标准名称。动作层支持上下身分组与权重，手部接触为简化约束。机位锁定后观察构图及越轴提示。
- 主机配置 `SSUI_WAN21_MODEL_DIR` 后使用 Wan2.1 T2V 1.3B 工作流，否则使用默认 Wan 工作流。需要 Video 扩展。AI 导演需要 LLM 扩展并设置 `SSUI_FILM_LLM` 为主机本地模型目录。“查询结果”可将完成的视频加入候选库。服务重启后请核对状态未知的任务，再决定是否重新提交。

## 验证与限制

仓库根目录执行 `yarn test:film`、`yarn build:film`、`yarn test:film:browser`。浏览器测试使用临时工程库、Playwright Chromium 和仓库 .venv，输出到 `test-artifacts/film/`。导出需要 Pillow、imageio-ffmpeg 和 H.264 编码器。

本机真实模型验证示例使用 PowerShell，模型目录按实际安装路径调整。

```powershell
$env:SSUI_WAN21_MODEL_DIR = "$HOME\.ssui-dev\models\wan-mac"
$env:SSUI_FILM_LLM = "$PWD\models\film-director"
$env:PYTHONUTF8 = "1"
yarn test:film:real --regenerate
yarn test:film:cut
yarn test:film:verify
```

1. 第一条通过 Film API 和本地 SSUI 执行器运行四个 Wan 镜头及一次自由排序。去掉 `--regenerate` 可复用已有样片。测试使用本地调度器，未覆盖生产 WebSocket 队列。
2. 第二条将真实素材导入独立的浏览器工程，加入两条合成声轨，调用 LLM 选择开场，确认提案、撤销、重做并导出。小模型可能无法正确理解自由排序，验收使用明确指定第三镜开场的指令。
3. 第三条解码 `output/film-real/` 下的成片，检查 144 帧画面重排、音效起点和工程包。跟随版在第 72 帧揭示戒指，J-cut 在第 60 帧先响，悬念版从戒指开始。帧号从 0 开始。剪辑和控制浏览器测试都通过 TaskScheduler 的 WebSocket 接口连接同一进程中的 Executor。

当前预演为简化人物和三机位。纯文本模式只使用提示词。控制模式可引导动作和构图，跨镜人物外观仍可能变化。输出 960×540、24 fps，单次编码最多 2400 帧、256 MiB 帧包。素材单件上限 512 MiB。工程包和导出使用内存暂存。支持硬切与淡入淡出。

## 三维预演驱动 Wan

在服务和执行器所在主机配置以下环境变量，重启服务和执行器。两者须能读取同一路径下的工程素材。控制模型和基础模型分目录存放，避免同名权重互相覆盖。

```powershell
$env:SSUI_WAN21_MODEL_DIR = "$HOME\.ssui-dev\models\wan-mac"
$env:SSUI_WAN_VACE_DIR = "$PWD\models\film-vace"
$env:SSUI_FILM_LLM = "$PWD\models\film-director"
```

- 基础目录提供 Wan2.1 1.3B 的 UMT5、分词器、VAE 和普通 DiT。VACE 目录放置 Wan-AI/Wan2.1-VACE-1.3B 的 `diffusion_pytorch_model.safetensors`，本次使用 SHA256 `c46a6f5f7d32c453c3983bbc59761ea41cd02ad584fb55d1a7ee2b76145847a2`。
- 先选片段和拍摄机位，设置人物动作、走位、机位关键帧、焦距与跟拍。选择「VACE · 姿态 + 深度」，设置种子和控制强度，再点「Wan 生成」。无人物的道具特写建议选深度。普通 Wan 支持「预演视频重绘」，重绘幅度越大，原画面保留越少。缺少控制模型时会拒绝对应请求。
- 「导出控制包」可独立核对 PNG 和 `camera.json`。场景以 24 fps 求值，按 8 fps 采样，尾部补最后一个有效源帧以满足 4n+1。实际拍摄机位决定 18 个骨骼点的投影、动作、遮挡深度和运镜，观察视角不会写入。深度为相机空间 Z 经固定焦点距离归一化的近白远黑图。相机世界矩阵和投影矩阵用于复查。轨迹通过逐帧重投影进入模型，模型没有独立的矩阵输入。
- 双路分别编码姿态与深度，每个扩散步计算两路 VACE 残差，按姿态占比加权，再按控制强度注入 DiT。属于软约束。调整姿态占比不会改变预演本身。点「查询结果」将完成的 Take 和对应控制包加入工程，选用后可导出成片。

### 监看与剪辑

- 左侧分镜与 V1 使用片段约 70% 处的画面作缩略图。点击镜头切换检查器。选择素材后，点击「双屏」，从监视器左上方切换场景预演、姿态骨架、深度图或重绘原帧。后三者读取生成任务冻结的 PNG。修改当前场景后，仍可检查旧 Take 的真实输入。
- 拖动监视器两侧及时间线上方的边界调整面板。双击边界复位。「网格」显示构图参考线，展开图标隐藏两侧面板。
- 拖动时间标尺定位。片段右边缘可滚动调整切点，波形可水平拖动调整偏移，锁定片段及素材余量规则仍然有效。波形来自第一声道的峰值。右侧可通过「摄影」「表演」快速定位到机位或演员参数。
- 「姿态 + 深度」默认使用预演 RGB 在 Wan VAE 中编码的视频作为起点。重绘幅度 0.35 更接近预演的运动和造型，设到 1 则从噪声起步。后者在本次测试中人物更写实，但举手和横摇跟随显著下降。控制强度调节 VACE 残差贡献，姿态占比调节姿态与深度的相对权重。无需改动预演即可生成多组候选。

### 复现实验

```powershell
yarn build:film
yarn test:film:control previs
yarn test:film:control both
yarn test:film:control:verify
yarn test:film:browser --studio
```

控制测试使用临时工程库、真实 TaskScheduler、WebSocket 和 Executor，在本机回环地址运行。静止、举手、横摇共用种子 145 和同一提示词。最后一镜半速并锁定，若已有 `output/film-real/zero_shot.wav` 则导入旁白。测试会覆盖 `output/film-real/both/` 内同名结果。验证脚本检查控制图、矩阵、源帧、生成帧差、剪辑顺序、声音和包内素材摘要。额外使用 OpenCV 在 384×224 样片里跟踪手部暖色色块与衣服青色色块，检查运动方向、位移和轨迹相关性。它只适用于这组测试的服装、光线及构图，无法作为通用人体关键点精度指标。最后一条命令重新导入工程，检查实际素材缩略图、波形、面板拖动、切点、撤销和三路控制图，并将截图保存到 `output/film-real/`。

桌面验收使用 `yarn build:desktop --config src-tauri/tauri.film.conf.json` 生成独立标识安装包。安装到仓库 `build/film-qa` 后运行 `yarn test:film:desktop`。已有真实工程包时使用 `yarn test:film:desktop --studio` 继续验证 WebView2 的深度与成片对照。测试设置只写入 com.ssui.film.qa，使用外部服务模式与隔离的回环端口。

### 写实人物与动作分离

在「生成」选择「写实 · 人物参考 + 姿态深度」。导入一张主体清楚、光线和服装符合全片要求的参考图，填写跨镜复用的角色描述。之后每镜只描述动作、景别、场景和光线。更换主角只影响后续生成。已选素材的生成记录保留当时的提示词、参考图、种子和引导参数。导出工程时请留意其中包含人物原图和提示词。

写实模式从噪声开始，不向视频输入提供三维预演 RGB。两路 Wan 2.1 VACE 控制共用参考帧，按姿态占比混合骨骼与深度残差。默认强度 0.95，姿态占比 0.9。画面过于僵硬时先降低强度。需要保持场景空间关系时尝试增加深度占比。摄影机通过逐帧投影影响控制图，模型不会直接执行外参。双屏逐帧检查屏幕位置、手掌边界与背景位移。参考图也可能让背景过于固定，尤其应检查横摇和推镜。

#### 复现《末班车》

服务端需配置 `SSUI_WAN21_MODEL_DIR` 和 `SSUI_WAN_VACE_DIR`。装好浏览器测试依赖，并准备好 `output/film-real/zero_shot.wav` 旁白。以下命令会覆盖同名验收文件。姿态度量额外使用 ONNX Runtime、OpenCV 和 [YOLOv8n-pose](https://huggingface.co/Xenova/yolov8n-pose/resolve/da4224085e2f6ce4c9ff9b670e28765194619db2/onnx/model.onnx)，放到 `models/film-pose.onnx`，校验 SHA-256 为 `04f6d2416266f2aba6c5ba8b26de33ed9eba3279f972ac02e33f9f1366547586`。此模型只用于验收。

```powershell
yarn build:film
yarn test:film:portrait
$env:FILM_SEED = "2025"
yarn test:film:cinema pan
$env:FILM_SUFFIX = "-natural"
yarn test:film:cinema close
yarn test:film:portrait --train --express
$env:FILM_SEED = "2025"
$env:FILM_SUFFIX = "-wide"
yarn test:film:cinema wave
Remove-Item Env:FILM_SUFFIX, Env:FILM_SEED
yarn test:film:motion wave-wide pan close-natural
yarn test:film:finish pan portrait wave-wide express close-natural
```

逐镜运行 cinema 以保存独立工程包供 finish 合并。输出目录为 `output/film-real/cinema`。motion 仅统计置信度高于 0.4 的关键点。位移以整幅画面宽、高归一化，边缘光流估测画面平移和缩放，可能受人物遮挡及局部运动影响。finish 校验控制包与参考图、通过浏览器导入并重新导出工程和成片，检查帧数、时长和音频，保存双屏截图。`guides.mp4` 从左至右分别为骨骼、深度与原始生成帧，每个受控镜头取实际剪入的 16 帧。

### Anny 参数化人体

右侧「人体」面板可分别调整主角和对话演员。「正面」「侧面」只显示选定演员，点「回到机位」恢复实际镜头。添加对话演员请使用「表演」。身高按静态网格的包围盒换算为厘米，体重、肌肉、围度等均为相对值。体型存放在工程 `bodies.lead` 和 `bodies.partner`，跨场景复用。旧工程使用默认成人体型。此前生成的视频和控制包保持原样，修改后需重新导出控制图或生成镜头。身高变化可能需要重构图。

使用 [Anny 0.6.2](https://github.com/naver/anny) 默认拓扑。构建时采样青年成人的性别体型、体重和肌肉网格及局部变化，运行时插值顶点和骨骼枢轴，截取每顶点权重最大的四根骨骼并归一化。局部形变是中性体型上的近似增量，极端组合可能穿插。104 根骨骼中目前以头部和肢体为主要驱动，手指随腕部运动。姿态控制仍使用 18 个点，鼻尖和耳部是头部局部估计。深度图走 GPU 蒙皮后的顶点。

运行和常规构建直接使用 public/anny，包含授权和修改声明。仅重新生成资产时在隔离的 Python 环境安装 `anny==0.6.2` 基础包，从仓库根目录运行 `python frontend/film_studio/tools/bake_anny.py`，再执行 `yarn build:film`、`yarn test:film`、`yarn test:film:browser --human`。最后一项将覆盖 output/film-real/anny 中的验收截图及控制包。

「表演 → SMPL-X 关节」导入用户自行准备的 JSON，顶层字段为数值 fps 和 joints，后者按帧、关节、XYZ 三层数组排列。采用 [SMPL-X 身体关节顺序](https://github.com/vchoutas/smplx/blob/main/smplx/joint_names.py) 的前 22 点，单位米，Y 向上，正面朝 +Z。按 24 fps 重采样，映射骨盆相对位移、颈至头方向和四肢方向。暂不解析模型、betas、轴角或 NPZ。
