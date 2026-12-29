# Video 扩展：本地视频生成模型接入说明

本扩展内置了 vendored [diffsynth 1.1.9](https://pypi.org/project/diffsynth/)（`extensions/Video/diffsynth`），
在引擎能力范围内支持 Wan 2.2（含 TI2V-5B / T2V-A14B / I2V-A14B）、Wan 2.1、HunyuanVideo、CogVideoX 等模型。

> diffsynth 目前最高只支持到 **Wan 2.2**；Wan 2.5/2.6/2.7 尚未被 diffsynth 集成，
> 需要走官方 Wan 仓库或 diffusers（不在本扩展范围内）。

## 依赖

macOS 的基础依赖和锁文件已包含 ModelScope、imageio/FFmpeg、SentencePiece、ftfy、pandas。
在根目录运行 `yarn install-requirements` 安装到 `.venv`。
AnimateDiff、CogVideoX、Wan 2.1 和 Wan 2.2 节点已接入设备选择；Wan 在现代 MPS 默认 BF16，
CPU 或旧版 macOS 使用 float32。AnimateDiff 已通过真实权重的 MPS 完整视频生成（最高实测 512×512、8 帧）；
Wan 1.3B 已通过下述分阶段完整短视频生成；Wan 2.2 TI2V-5B 也已通过独立 MPS 短视频流程；Wan Fun/14B 和 A14B 仍待完整验证。
Wan 2.2、Hunyuan、H3 等的支持边界见 [Mac 模型支持检查](../../doc/MacModelSupport.md)。

Windows 安装环境需要补充 `modelscope==1.26.0`（Wan 系列节点下载权重时使用）。
已加入 `dependencies/requirements-windows.txt` 与 `requirements-windows-amdgpu.txt`；
改依赖后请在有 venv 的机器上重新生成锁文件：

```bash
yarn update-lock:no-upgrade
```

## Mac 完整 AnimateDiff 流程

当前工作树已有独立 `.venv` 时，在根目录执行：

```bash
# 首次下载约 3.7GB，固定版本并校验 SHA-256；后续复用本地文件。
yarn test:video:smoke --download-only
# 实际经过 SSUI 沙盒工作流、真实模型推理、MP4 编码与解码校验。
yarn test:video:smoke --local-files-only --workflow --device mps --size 256 --frames 8 --steps 20
```

产物在 `output/video-smoke/`：`animatediff.mp4`、`preview.png`、`report.json`。
`--output` 可指定其他输出目录。无 MPS 的机器可用 `--device cpu`，但运行会慢很多。
普通测试不会自动下载这些权重。真模型回归单独运行：

```bash
SSUI_RUN_MODEL_TESTS=1 SSUI_VIDEO_MODEL_DIR="$PWD/models/video-smoke" yarn test_on model.diffsynth_model_test
```

桌面端可打开 `examples/advance/workflow-video-mac.py`，使用 `txt2vid_animatediff`。
默认 256×256、8 帧、20 步；按内存和耗时再提高尺寸。模型默认读取本仓库
`models/video-smoke/`，也可用 `SSUI_ANIMATEDIFF_CHECKPOINT` 和
`SSUI_ANIMATEDIFF_MOTION` 指向其他本地文件。准备/读取节点参数时不加载模型。
两阶段生成均使用指定 seed；MPS 的随机噪声在 CPU 上生成后传入 GPU。

## Mac 低内存 Wan 1.3B 流程

根目录新增 `yarn test:wan:smoke`，使用固定版本的官方 `Wan-AI/Wan2.1-T2V-1.3B`。
首次下载约 17.6GB，校验三个权重的 SHA-256。三个独立进程依次执行：
UMT5 文件映射和逐层 MPS 编码、BF16 DiT 去噪、float32 VAE 解码。
每阶段退出后释放模型，避免文本编码器、DiT、VAE 同时驻留统一内存。

```bash
yarn test:wan:smoke --download-only
yarn test:wan:smoke --local-files-only --size 256 --frames 9 --steps 30
```

输出目录为 `output/wan-mac/`，包含 `wan.mp4`、`preview.png`、`report.json`，
以及用于排错的提示词编码和 latent。帧数必须为 `4n+1`，尺寸必须为 16 的倍数。
报告记录阶段耗时、进程 RSS、系统可用内存和交换空间；系统指标也包含其他应用的影响。
已在本机 16GB Mac / Torch 2.4.1 实测 256×256、9 帧、30 步成功，约 97 秒，
生成约 1.1 秒的橘猫行走视频。后续帧有模糊和重影，仅证明低内存完整链路可用。
128×128 / 8 步虽能编码 MP4，但仅形成色块，不能作为质量通过的样例。
已验证产物保存在 `output/wan-mac-preview/`。

此脚本为独立低内存入口，已有 Wan 14B / Fun 节点不会自动使用它。

## 节点一览

### Wan 2.2（进程内推理，权重经 ModelScope 自动下载）

`ssui_video/Wan22.py`：

| 节点 | 模型 | 说明 | 显存建议 |
|------|------|------|----------|
| `Wan22TextToVideo` | Wan-AI/Wan2.2-TI2V-5B | 文生视频 | 24GB+ |
| `Wan22ImageToVideo` | Wan-AI/Wan2.2-TI2V-5B | 图生 / 首尾帧视频 | 24GB+ |
| `Wan22T2VA14BTextToVideo` | Wan-AI/Wan2.2-T2V-A14B | MoE 双专家文生 | 48GB+（24GB 建议改 FP8） |
| `Wan22I2VA14BImageToVideo` | Wan-AI/Wan2.2-I2V-A14B | MoE 双专家图生 | 48GB+（24GB 建议改 FP8） |

权重下载到 `models/`（可用环境变量 `SSUI_WAN_MODEL_ROOT` 覆盖），
文本编码器 / tokenizer / VAE 与 Wan2.1 共享，会自动重定向下载。
Mac 不支持这里的 CUDA FP8 路径。CPU 卸载仍占统一内存，不能据此保证 16GB Mac 可以加载完整 Wan 权重。

### LTX-2.5（独立 venv + subprocess）

`ssui_video/LTX2.py`：

| 节点 | 管线 | 权重 |
|------|------|------|
| `LTX2TextToVideo` | `ltx_pipelines.distilled`（8 步蒸馏，最快） | `ltx-2.5-22b-distilled-transformer-bf16.safetensors` |
| `LTX2ImageToVideo` | `ltx_pipelines.ti2vid_one_stage`（单阶段，40 步） | `ltx-2.5-22b-dev-transformer-bf16.safetensors` |

LTX-2.5 官方栈要求 **Python>=3.12 / PyTorch~=2.7 / CUDA>=12.7**，与 SSUI 主环境（torch 2.4.1）冲突，
所以必须建独立 venv（建议放仓库根目录的 `ltx-venv/`）：

```bash
git clone https://github.com/Lightricks/LTX-2.git && cd LTX-2
uv sync --extra natten        # Windows/macOS 自动跳过 natten，走 Triton/eager 后端
# 或: pip install -e "packages/ltx-pipelines[all]"
```

权重（HF 门控仓库 `Lightricks/LTX-2.5`，约 66 GiB，需先同意许可并登录）：

```bash
hf auth login
hf download Lightricks/LTX-2.5 \
    diffusion_models/ltx-2.5-22b-distilled-transformer-bf16.safetensors \
    diffusion_models/ltx-2.5-22b-dev-transformer-bf16.safetensors \
    text_encoders/gemma4-12b-with-proj-ltx-2.5-bf16.safetensors \
    vae/ltx-2.5-video-vae-bf16.safetensors \
    vae/ltx-2.5-audio-vae-bf16.safetensors \
    latent_upscale_models/ltx-2.5-latent-spatial-upscaler-x2-bf16-1.0.safetensors \
    --local-dir models/ltx-2.5
```

节点默认按上述目录布局找权重；如不满足，用环境变量覆盖：

```text
SSUI_LTX_PYTHON      LTX venv 的 python（默认探测 ltx-venv 与系统 python）
SSUI_LTX_MODEL_ROOT  权重根目录（默认 models/ltx-2.5）
SSUI_LTX_TRANSFORMER / SSUI_LTX_TRANSFORMER_DEV / SSUI_LTX_TEXT_ENCODER /
SSUI_LTX_VIDEO_VAE / SSUI_LTX_AUDIO_VAE / SSUI_LTX_SPATIAL_UPSAMPLER  单个权重路径
```

### MiniMax H3（独立 venv + subprocess）

`ssui_video/MiniMaxH3.py` + `ssui_video/h3_runner.py`：

| 节点 | 任务 | 说明 |
|------|------|------|
| `H3TextToVideo` | t2va | 文生视频 + 原生音频，768p |
| `H3ImageToVideo` | fl2va | 首帧 / 首尾帧视频 + 原生音频，768p |

H3 是 33B 全模态 DiT，效果最接近 Seedance 2.0 的开源模型，但本地推理很吃硬件：
80GB 单卡可用 bf16 + 自动 offload；24-32GB 可选 `int8`（需 torchao）。
消费级显卡还可显式选择 `nf4`，使用 DiffSynth-Studio 的 pruned NF4 权重与磁盘卸载；
官方标称最低 7GB 显存，但仍需约 26GiB 本地权重空间和足够的系统内存/磁盘交换空间。
H3-Context-IR 与 2K 重生成模块官方未开源，本地只能到 768p；
想复现官方效果需按 [Prompting Guidance](https://github.com/MiniMax-AI/MiniMax-H3) 自行预处理提示词。

独立 venv（建议 `h3-venv/`，Python>=3.12）：

```bash
hf auth login   # 先同意 MiniMaxAI/MiniMax-H3 的许可
python -m venv h3-venv
h3-venv/Scripts/pip install -U torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu128
h3-venv/Scripts/pip install -U "diffusers" "transformers" "torchao" "pyav" "Pillow" "sentencepiece" "accelerate"
```

> diffusers 的 `ModularPipeline` / MiniMax-H3 支持是较新特性，请安装最新版。

NF4 使用当前 DiffSynth-Studio，而不是扩展中兼容旧节点的 vendored 1.1.9。可在同一
H3 venv 中安装 GitHub main，或用 `SSUI_H3_DIFFSYNTH_ROOT` 指向源码 checkout；并安装
`bitsandbytes`（Windows AMDGPU 使用仓库 AMD requirements 中的 ROCm wheel）。下载
`DiffSynth-Studio/MiniMax-H3-NF4` 的以下四个文件到 `models/minimax-h3-nf4/`：

```text
minimax-h3-fl2va-pruned-nf4.safetensors
minimax-h3-text-encoder-nf4.safetensors
video_vae_nf4.safetensors
audio_vae_nf4.safetensors
```

环境变量：

```text
SSUI_H3_PYTHON   H3 venv 的 python（默认探测 h3-venv 与系统 python）
SSUI_H3_MODEL_ID 模型仓库 id（默认 MiniMaxAI/MiniMax-H3）
SSUI_H3_NF4_MODEL_ROOT NF4 四个权重文件的目录（默认 models/minimax-h3-nf4）
SSUI_H3_DIFFSYNTH_ROOT 当前 DiffSynth-Studio 源码目录（已安装到 venv 时可省略）
SSUI_H3_PROCESSOR_MODEL_ID processor 仓库（默认 MiniMax/MiniMax-H3）
SSUI_H3_VRAM_RESERVE_GIB 为激活和桌面预留的显存 GiB（默认 2）
```

## 工作流示例

`examples/advance/workflow-video-local.py` 已包含全部节点的示例 workflow：

```text
txt2vid_wan22 / img2vid_wan22 / txt2vid_wan22_a14b / img2vid_wan22_a14b
txt2vid_ltx25 / img2vid_ltx25
txt2vid_h3 / img2vid_h3
```

## 引擎升级说明

- diffsynth 由仓库原 vendored 版本整体替换为 PyPI `diffsynth==1.1.9` 源码（含本仓库的 Mac 兼容性补丁，git 可回滚）。
- 1.1.9 新增 `pipelines/wan_video_new.py`（Wan 2.2 系列入口，`WanVideoPipeline.from_pretrained`）与
  `models/wan_video_dit_s2v.py`、`wan_video_mot.py`、`wan_video_animate_adapter.py` 等。
- 顶层 `diffsynth.WanVideoPipeline` 仍是旧版（Wan 2.1），Wan 2.2 节点显式导入
  `diffsynth.pipelines.wan_video_new.WanVideoPipeline` 与 `diffsynth.utils.ModelConfig`。
- 旧节点（Wan2 / Hunyuan / CogVideo）使用的 `from_model_manager`、`download_models` 等 API 在 1.1.9 中原样保留。

## Qwen-Image 节点

本扩展同时拥有仓库 vendored DiffSynth 运行时，因此
`ssui_video.QwenImage` 在这里提供 Qwen-Image 生成和参考图编辑节点，
避免在 Image 扩展中重复打包同一套推理实现。

默认生成模型为 `Qwen/Qwen-Image`，参考编辑默认使用当前 vendored
DiffSynth 支持的多参考图模型 `Qwen/Qwen-Image-Edit-2509`。只有调用
`QwenImageModel.load()` 或 `QwenImageEditModel.load()` 时才会下载权重。

像素游戏资产可直接使用一体化节点 `QwenPixelArtGenerate` 与
`QwenPixelArtEdit`。两者默认采用已经在 32 GiB AMD GPU 上实测通过的
512×512、20 步、CFG 1.0 生成参数，并直接输出 64×64、24 色的像素网格
（默认以 4 倍 nearest-neighbor 尺寸预览）。通用节点 `QwenImageGenerate`
与 `QwenImageEdit` 仍保留，用于非像素工作流或自定义后处理。

可用环境变量：

```text
SSUI_QWEN_IMAGE_MODEL_ROOT       权重目录（默认 models）
SSUI_QWEN_IMAGE_DOWNLOAD_SOURCE  ModelScope（默认）或 HuggingFace
SSUI_QWEN_IMAGE_VRAM_LIMIT_GIB   低显存模式的模型常驻显存上限（GiB）
```

`low_vram=True` 会让各组件在阶段之间驻留 CPU，降低显存占用，但仍需要
较大的系统内存和磁盘空间；当前 SSUI Qwen-Image 节点要求 CUDA。32 GiB
显存运行 512×512 时，可在模型加载参数中设置 `vram_limit_gib=24`，为激活
和 VAE 解码预留空间。设为 `0` 时沿用自动值或上述环境变量。

## Windows AMD / ROCm validation

On Radeon AI PRO R9700 (gfx1201), Windows Python 3.12 and Torch
2.9.1+rocm7.2.1, the real AnimateDiff SSUI sandbox workflow generated and
round-trip decoded a 512x512, 16-frame MP4 (seed 42, 20 steps). Model loading
plus generation took 40.5 seconds after initial kernel warmup, with 3.92 GiB
peak allocated VRAM and 2.69 GiB peak process working set. The orange-cat
sequence shows changing legs/tail across the clip; this is a short smoke test,
not a long-video quality guarantee. A 256x256 lake example was nearly static
and missed the requested sailboat, so successful encoding alone is insufficient.

```powershell
yarn test:video:smoke --device cuda --size 512 --frames 16 --steps 20 --workflow --prompt "A small orange cat walking slowly across a green lawn, daylight, fixed camera, realistic video."
```

`cuda` is also PyTorch's device name on ROCm. Reports include HIP version,
GPU name, peak allocated VRAM and (on Windows) peak process working set.
The preview samples the entire clip instead of only its first frames.
Wan 2.1 T2V-1.3B also passed full staged generation on this host: 512x512,
17 frames at 8 FPS, seed 42, 30 steps and CFG 5. All three pinned checkpoints
passed SHA256 verification. Text encoding took 14.6 seconds, denoising 26.9
seconds and FP32 VAE decoding 178.8 seconds (237.4 seconds including checkpoint
verification and subprocess startup). Peak allocated VRAM was 14.86 GiB during
decode; peak process working set was 9.90 GiB during text encoding. The system
retained at least 5.75 GiB available RAM. MP4 round-trip checks passed, and sampled
frames show a coherent orange cat taking steps. The 256x256 trial had visible
ghosting; this short 512px sample does not certify long-video quality or larger
Wan variants. These measurements describe the staged model runner.

```powershell
yarn test:wan:smoke --device cuda --size 512 --frames 17 --steps 30
```

Windows ROCm 7.2's hipBLASLt crashed natively while selecting a BF16 matrix
multiplication algorithm in Wan denoising. Wan node loaders and the staged smoke
entry now select regular hipBLAS through PyTorch's `preferred_blas_library` API.
This preference is process-wide and limited to Windows ROCm 7.2 GPU runs; it is
not applied on CPU, MPS, NVIDIA CUDA or other ROCm versions. The installed Torch
build warns that this API is experimental/unsupported on Windows, but the full
generation above validates its effect on this host. Revalidate on SDK upgrades.

The download entry checks disk space before fetching missing weights. The CPU
BF16 LayerNorm offload regression, opt-in real-dependency runtime suite and eight
device-policy tests pass; these small tests are separate from the real-model run.

### Wan 1.3B SSUI workflow

Open `examples/advance/workflow-video-wan21.py` and select `txt2vid_wan21_13b`.
Download the pinned weights once with `yarn test:wan:smoke --download-only`.
The local loader uses `models/wan-mac` by default; set `SSUI_WAN21_MODEL_DIR`
to use a different directory. Preparing the workflow does not load/download
weights. The default controls are 512x512, 17 frames, 30 steps and CFG 5.
UMT5/VAE checkpoints are memory-mapped on CPU before pipeline offloading.

```powershell
yarn test:wan:smoke --device cuda --local-files-only --workflow --size 512 --frames 17 --steps 30
```

This command exercises the real sandbox, model loader, generation node and
executor video exporter, then decodes both exported MP4 files to check frame
counts/dimensions. The executor accepts both SSUI `Image` wrappers (returned by
Wan) and PIL frames. `executor_result.json` records the actual executor output.
The workflow smoke uses untiled decoding; the interactive node defaults to tiled.

On the same R9700 host, the full workflow passed with 179.1 seconds wall time,
7.51 GiB peak allocated VRAM and 16.73 GiB peak process working set. It uses BF16
VAE decoding, unlike the staged FP32 decode above. Sampled frames show coherent
cat motion. System available RAM reached 1.93 GiB, so this single-process path
is not certified for a 16 GiB RAM machine. The staged runner remains the lower
RAM option. Browser rendering and other Wan model variants remain unverified.

The Wan embedding offload path now transfers weights directly to the computation
device instead of first deep-copying the ~2 GiB UMT5 embedding on CPU. Repeating
the same 512px workflow reduced peak process working set from 16.73 to 14.84 GiB
(1.89 GiB less), with unchanged 7.51 GiB peak VRAM. All 17 decoded MP4 frames were
pixel-identical to the preceding run. This warmed run took 68.4 seconds total;
cache/warmup differences mean the speed change is not attributed to this fix.
This still does not establish that the complete workflow fits a 16 GiB RAM host.

## 可选量化（本地 3D / 视频）

`examples/advance/workflow-video.py`、`workflow-video-local.py` 和
`workflow-3d.py` 中新增的 `img2mesh_quantized` 的模型选项中增加了 `quantization`。新选项默认 `none`，
保留模型原有精度；准备工作流只登记控件，不下载或量化权重。

| 模型 | 可选值 | 量化范围 |
| --- | --- | --- |
| Wan 2.1 / Fun、Wan 2.2（含 A14B 双专家） | `none` / `fp8` | DiT 权重以 FP8 E4M3 存储，运行时精度计算（CUDA 通常 BF16）；文本编码器、VAE、CLIP 保留原精度 |
| Hunyuan T2V / I2V | `none` / `fp8` | DiT 使用 FP8 存储和 BF16 计算；其余组件保持原精度 |
| CogVideo | `none` / `int8` | TorchAO INT8 weight-only Linear：DiT 和文本编码器；VAE 保留原精度 |
| AnimateDiff | `none` / `int8` | TorchAO INT8 weight-only Linear：UNet 和文本编码器；卷积、VAE、运动模块保留原精度 |
| Trellis | `none` / `int8` | TorchAO INT8 weight-only Linear：两级 flow 和图像条件编码器；几何、纹理解码器保持原精度 |
| LTX-2.5 / MiniMax H3 | 已有节点选项 | 继续使用各自独立虚拟环境中的 `fp8-cast` / `int8` 实现 |

Python 调用保持兼容，量化在模型加载时选择：

```python
model = Wan2T2VModel.load(quantization="fp8")
model = CogVideoModel.load(quantization="int8")
model = TrellisModel.load("jetx/trellis-image-large", quantization="int8")
model = AnimateDiffModel(quantization="int8")
```

自定义工作流可以用 `ssui.quantization.FP8Quantization` 或
`Int8Quantization` 注册模型加载选项；先检查 `config.is_prepare()`，
在准备阶段构造空模型，执行阶段再将选项传给 `.load()`。

INT8 为可选依赖，需要在**模型实际使用的 Python 环境**安装与 PyTorch
匹配的 `torchao`。没有该依赖时，`none` 模式不导入它；选择 `int8`
会在下载权重前给出明确错误，不会静默退回全精度。
CPU 回归覆盖仓库固定的 PyTorch 2.4.1 + TorchAO 0.5.0，以及
PyTorch 2.10.0 + TorchAO 0.15.0；未验证这些组合的 CUDA 内核或完整模型生成。
INT8 逐层使用 FP32 计算量化比例，再恢复权重对外声明的原始浮点 dtype，
避免 BF16 比例舍入导致 INT8 端点溢出，同时保留原有激活精度。
实现采用 [TorchAO Int8WeightOnlyConfig](https://docs.pytorch.org/ao/stable/api_reference/generated/torchao.quantization.Int8WeightOnlyConfig.html)
的逐通道权重量化，不量化激活，也不替换 Trellis SparseLinear 的前向接口。

FP8 模式需要 PyTorch 提供 `float8_e4m3fn`。这里通过 DiffSynth 的
存储/计算精度分离执行，不能将整个 pipeline 的计算 dtype 改成 FP8。
Wan 2.1/Fun 的 DiT 使用按层换入，避免加载时先将完整 DiT 放入 GPU。

量化降低的是指定权重的常驻存储，不代表总峰值内存等比例下降。
当前加载器仍需读取原始 checkpoint；主内存加载峰值、视频激活、注意力、
VAE 解码及输出帧仍受模型、分辨率、帧数影响。量化也可能影响质量或速度，
具体显存下限需要在目标 GPU 上用固定输入验证。

FP8 存储在 MPS 上会提前拒绝；Trellis 的独立 MPS runner 目前只支持 `none`。现有 `img2mesh(model, image)` 接口保持不变。


## 可选 LoRA 推理

模型面板提供本地 LoRA 权重文件路径和强度；路径留空或强度为 0 时禁用，默认强度为 1。
支持 Wan 2.1（Fun、T2V、I2V、本地 1.3B 和常驻版）、Wan 2.2 TI2V-5B、
CogVideoX（DiffSynth 5B 和 Diffusers 2B）、AnimateDiff 的 SD1 基础模型、
HunyuanVideo 文生与图生视频，以及本扩展内的 Qwen-Image / Qwen-Image-Edit-2509。
字段会随模型面板状态保存。

Wan 2.2 T2V-A14B / I2V-A14B 使用双专家，面板分别填写高噪声和低噪声 LoRA。
Python 对应 `high_noise_lora_path` / `high_noise_lora_weight` 和
`low_noise_lora_path` / `low_noise_lora_weight`，不会自动把单个文件应用到两个专家。
其他入口使用 `lora_path` / `lora_weight`：

```python
from ssui_video.Wan22 import Wan22TI2VModel, Wan22T2VA14BModel

model = Wan22TI2VModel.load(lora_path="D:/Models/lora/wan5b.safetensors", lora_weight=0.8)
moe = Wan22T2VA14BModel.load(
    high_noise_lora_path="D:/Models/lora/high.safetensors", high_noise_lora_weight=0.8,
    low_noise_lora_path="D:/Models/lora/low.safetensors", low_noise_lora_weight=0.6,
)
```

LoRA 必须匹配基础模型的版本、架构和目标层；图像、视频、文本适配器不能互换。
Wan / Qwen-Image 的通用加载器接受 DiffSynth / PEFT 的 `lora_A` / `lora_B` 权重键；
旧版 ModelManager 另支持底层已实现的 Civitai 转换。未匹配的适配器会报错。
AnimateDiff 这里支持基础 SD1 风格/角色适配器，不包含 Motion LoRA。
每个入口接收单个文件，双专家各接收一个，不提供训练或任意格式转换。

适配器在 INT8 量化、显存卸载包装之前应用；FP8 存储合并逐层使用浮点算术后恢复存储精度，
因此会有 FP8 舍入。加载后修改路径或强度需重新加载模型，不能在同一个实例上撤销已合并的权重。
新式 Wan / Qwen-Image 会先检查目标层与形状。Hunyuan 的历史 `HunyuanVideoLoraModel`
仍会原地修改传入模型；建议使用新的 `HunyuanVideoModel.load(lora_path=..., lora_weight=...)`。

验证：`yarn test_on lora_adapter_test` 使用真实小型 safetensors 和 PyTorch 参数验证权重变化、
负强度、FP8 存储、错误处理，并通过桩验证节点路由、双专家与缓存隔离。
`yarn test_on diffusers_lora_test` 另外用随机微型 FLUX.2 Transformer 验证真实 Diffusers / PEFT
文件加载和正负强度的层输出变化。这些检查不代替各预训练模型搭配真实适配器的视频生成验证。

## Apple Silicon 独立视频运行时（2026-10-28）

主环境继续使用 Torch 2.4.1；LTX/H3 使用隔离环境，固定官方源码版本，避免污染已有视频、3D 和动作模型依赖：

```bash
python3.12 -m venv .venv/video-mps
.venv/video-mps/bin/python -m pip install -r dependencies/requirements-video-mps.txt
SSUI_VENV_PATH="$PWD/.venv/video-mps" yarn test:video:external-mps
```

节点自动探测 `.venv/video-mps/bin/python`；显式 `SSUI_LTX_PYTHON` / `SSUI_H3_PYTHON` 优先。
该环境实测 Torch 2.14.1、Transformers 5.14.1；固定 LTX 源码包含 Apple fused MPS SDPA。
LTX 默认关闭 FP8，runner 在 MPS 上拒绝 CUDA 量化参数和 CPU 回退。H3 原始权重路径使用 MPS 逐层 Accelerate offload；int8/NF4 仍只适用于 CUDA，不能视为 MPS 支持。
H3 只加载所选 workflow 的组件，避免额外加载另一份 33B transformer。

`test:video:external-mps` 使用随机小模型，实际验证 H3 音视频 DiT、MPS sequential offload、LTX 完整小型视频 DiT 和 fused attention，并与 CPU 数值比较；不下载完整权重，也不证明最终成片质量。
LTX-2.5 权重需要 Hugging Face 仓库授权及命令行登录；当前已获授权且五个固定权重下载完成。词嵌入用后卸载及 64-token 投影分块后，真实蒸馏模型 CLI 已完成 MPS 音视频生成：128×128 / 9 帧 / 24 fps，产物 `output/ltx-mps/ltx.mp4`。极小样片主要为草地纹理，未清晰呈现猫，不能代表正常生成质量或节点 UI 端到端验证。

CogVideo 节点现以安全精度暂存 CPU 权重，分阶段移动文本编码器/VAE，并逐层在 MPS 执行 DiT；切片计算设备与权重存储设备分离。Hunyuan 节点及卸载层同样使用 MPS，详细实测边界见 `doc/MacModelSupport.md`。

Wan 2.2 TI2V-5B 独立低内存入口（复用 `models/wan-mac` 的 UMT5）：

```bash
yarn test:wan22:smoke --size 128 --frames 5 --steps 4
```

固定官方模型 revision；三个阶段分进程执行，DiT 使用 mmap-backed CPU 权重并逐层上传 MPS。该入口只覆盖 TI2V-5B 文生视频，不代表 A14B 双专家或图生视频通过。

真实 CogVideoX-5B / Hunyuan T2V 的低内存独立入口（先下载，随后生成）：

```sh
SSUI_VENV_PATH="$PWD/.venv/video-mps" yarn test:cogvideo:smoke --download-only
SSUI_VENV_PATH="$PWD/.venv/video-mps" yarn test:cogvideo:smoke
SSUI_VENV_PATH="$PWD/.venv/video-mps" yarn test:hunyuan:smoke --download-only
SSUI_VENV_PATH="$PWD/.venv/video-mps" yarn test:hunyuan:smoke
```

默认 128×128、9 帧、4 步，分别约 222 秒和 464 秒，输出 MP4 和包含 MPS
阶段检查的 `report.json`。这些低步数样例主要是色块，只验证完整计算流程。
原 vendored 节点的设备/卸载改动通过小型数值回归；不能把独立入口测试等同于
原节点完整权重测试。CogVideo 短片要求 8n+1 帧且至少 9 帧。

H3 的固定版本 T2VA 验证入口（约 144GB 原始权重，只下载一个 DiT）：

```sh
SSUI_VENV_PATH="$PWD/.venv/video-mps" yarn test:h3:smoke --download-only
SSUI_VENV_PATH="$PWD/.venv/video-mps" yarn test:h3:smoke
```

默认 128×128、124 帧、`--steps 2`（调度器实际 1 次 DiT 调用）；通过节点使用的 runner 推理，并检查 MP4 视频和音轨。完整 H3 至少需要约 5 秒，22 帧只满足 VAE 对齐、不能用于完整管线。
H3 的 MPS 路径通过 Accelerate 按需从本地 safetensors 读取每层权重，避免保留完整 CPU state dict。音频 VAE 约 0.6GB，因 weight_norm
钩子不兼容逐层卸载而常驻 MPS；文本编码器、DiT 和约 10GB 视频 VAE 逐层执行。

旧的完整 H3 测试曾伴随系统 watchdog 重启；用户要求恢复后，新增磁盘读取路径已完成真实 T2VA CLI，
耗时约 149 秒，输出 `output/h3-mps/h3.mp4`：128×128 / 124 帧 / 24 fps，含 32 kHz 音频。
文本、去噪、视频及音频解码均记录到 MPS 输出并通过有限值检查。此低步数样片仍是模糊纹理，
不代表质量达标、I2V/ref2va 或节点 UI 已完整验证。MPS 上必须提供本地模型目录。
冒烟父进程每秒检查可用内存和 swap，覆盖模型加载阶段；低于 1.5 GiB 可用内存或 swap
增长超过 2 GiB 就终止，另保留 MPS 分配上限及逐层检查。

LTX 默认使用磁盘卸载；MPS 磁盘路径使用一个主机缓冲和一个 GPU 缓冲并关闭预取。冒烟脚本保留系统内存/swap 保护，进一步将词嵌入用后卸载、投影分块并按层卸载，以及过滤去噪模型不使用的连接器权重；全部模型计算仍在 MPS。固定版本蒸馏模型的复现入口：

```sh
SSUI_VENV_PATH="$PWD/.venv/video-mps" yarn test:ltx:smoke --download-only
SSUI_VENV_PATH="$PWD/.venv/video-mps" yarn test:ltx:smoke
```

默认 128×128、9 帧；runner 禁止 CPU 回退，测试记录实际层输出设备，并由父进程
监控系统可用内存及 swap 增长。该保护不是系统绝不会卡顿的保证。

### 自动资源策略

视频与 TRELLIS 3D 入口共用 SSUI 的内存、显存预算和一次性磁盘确认。
DiffSynth 的 Wan / Wan2 / Wan2.2、CogVideo、Hunyuan、AnimateDiff 在 CPU 上加载，
再按预算常驻显卡或使用逐层卸载；不会同时套用两套显存管理钩子。
LTX 会根据预算调整原生 `--offload`，即使手动选择 disk 也必须通过一次性确认。
H3 独立环境需安装 psutil，使用 Hub 权重大小元数据做预检；旧版 diffusers 缺少
`offload_to_disk_path` 时会明确停止，请升级独立环境。
资源策略和验证边界见 [资源监控说明](../../doc/ResourceMonitoring.zh.md)。

# Blender 3D scene composite

`examples/advance/workflow-video-3d-composite.py` exposes two workflows:
`composite_existing_mesh` accepts an uploaded video and an existing `Mesh`, and
`generate_and_composite` creates an image with Qwen-Image and a 3D mesh with
Pixal3D before compositing it. The latter requires those models and a CUDA GPU.
Both workflows now call `CompositeWithBlender`: OpenCV supplies feature tracks,
Blender solves the 3D camera and renders the GLB from that camera, then the
transparent frames are composited with the original video and audio. The output
links to a `.blend` project and a JSON solve report with reprojection error,
camera-frame count, and translation span. The older `Composite3DPreview` node
remains available for a quick CPU preview.

In the video uploader, click the target point on the first frame to override the
text location suggestion. Without a click, the workflow uses an automatic
suggestion. Set
`SSUI_SCENE_GROUNDER_URL` to an HTTP service accepting JSON
`{"prompt": "...", "image_jpeg_base64": "..."}` and returning
`{"point": [x, y], "confidence": 0.0..1.0}` (normalized image coordinates).
Without a configured vision service, the fallback uses rough spatial words and
reports low confidence. The result preview shows the source and confidence.

Blender solving requires a continuous shot with at least 12 frames, sufficient
texture, and camera parallax. The node rejects low-quality solves rather than
substituting a 2D transform. The clicked point is placed on an estimated plane
near reconstructed feature points; the footage does not establish absolute
world scale. The current compositor still lacks foreground depth occlusion and
automatic lighting match. Text-to-3D model inference is separate from the
camera-solve acceptance test.

Run the synthetic video check with `yarn test:scene-composite` in an SSUI Python
environment containing OpenCV, trimesh, imageio, and imageio-ffmpeg.
Run `yarn test:blender-scene` for the real Blender camera-solve/render test on
the generated parallax clip. Set `BLENDER_EXECUTABLE` to a normal Blender binary
or use the repository's Windows MSIX Blender launcher when installed.

## HunyuanVideo 1.5 和 LongCat-Video

在 `examples/advance/workflow-video-local.py` 中选择下列工作流。准备参数时不会下载模型。
首次生成需要能访问对应模型仓库，或事先准备本地权重。

| 工作流 | 输入与输出 |
| --- | --- |
| `txt2vid_hunyuan15` / `img2vid_hunyuan15` | 480p 文生 / 图生视频，默认 121 帧，24 fps |
| `txt2vid_longcat` / `img2vid_longcat` | 文生 / 首帧图生视频，默认 832×480、93 帧、15 fps |
| `extend_longcat` | 读取 Video 的内存帧或文件，用最后最多 17 帧续写，仅返回新增片段 |

混元 1.5 使用 Diffusers 的 HunyuanVideo15Pipeline 和 HunyuanVideo15ImageToVideoPipeline。
默认从 Hugging Face 加载 `hunyuanvideo-community/HunyuanVideo-1.5-Diffusers-480p_t2v` 和
`hunyuanvideo-community/HunyuanVideo-1.5-Diffusers-480p_i2v`。可分别设置 `SSUI_HUNYUAN15_T2V`
和 `SSUI_HUNYUAN15_I2V` 指向含 model_index.json 的完整 Diffusers 目录。CUDA 默认启用
模型 CPU 卸载，需要 Accelerate。旧版混元节点和权重保持独立。

LongCat 通过 ModelScope 加载 `meituan-longcat/LongCat-Video/dit` 下的权重，复用
`Wan-AI/Wan2.1-T2V-1.3B` 的 UMT5、分词器和 VAE。根目录依次取
`SSUI_WAN_MODEL_ROOT`、`SSUI_MODEL_DIR`、`models`。参考帧等比缩放后居中裁剪。
总帧数和参考帧数均为 4n+1，至少留出 4 帧生成空间。默认用 17 帧续写时返回 76 帧，
拼接前请确认原片也是 15 fps 且尺寸匹配。不会自动重采样或保留音轨。

用 `yarn test_on video_generation_test` 检查节点行为。将 `SSUI_RUN_VIDEO_RUNTIME_TESTS`
设为 `1` 可额外验证工作流准备、依赖导入及小型随机权重前向计算，无需下载预训练模型。

### 真实权重短片测试

测试使用同一段红色玩具车提示词、种子 42、25 帧、20 步，逐个运行。默认从模型仓库加载。
本地已有完整 Diffusers 目录时设置 `SSUI_HUNYUAN15_T2V`。LongCat 可设置
`SSUI_LONGCAT_DIT_DIR` 指向独立的 DiT 分片目录，包含全部
`diffusion_pytorch_model*.safetensors`，请勿混放 FP32 和 BF16 两套分片。
使用本地文件时仍需准备上述 Wan 共享组件。PowerShell 示例假定这些文件都已就绪。

```powershell
$env:SSUI_RUN_MODEL_TESTS = "1"
$env:SSUI_MODEL_OUTPUT_DIR = "$PWD/output/video-real"
$env:SSUI_HUNYUAN15_T2V = "$PWD/models/Hunyuan15-t2v"
$env:SSUI_LONGCAT_DIT_DIR = "$PWD/models/meituan-longcat/LongCat-Video/dit-bf16"
$env:HF_HUB_OFFLINE = "1"
yarn test_on model.local_generation_test.LocalGenerationTest.test_hunyuan15
yarn test_on model.local_generation_test.LocalGenerationTest.test_longcat
```

每次生成后重新解码 MP4，验证帧数、尺寸和像素变化。result.json 的耗时包括模型加载和推理，
不含 MP4 编码。峰值为 PyTorch CUDA 分配量，未计入主机内存和 CUDA 驱动开销。
`SSUI_VIDEO_TEST_FRAMES` 和 `SSUI_VIDEO_TEST_STEPS` 可覆盖测试帧数和步数。

### H3ReferenceToVideo（实验性）

使用当前 SSUI Python，按顺序输入最多两张图和一个本地视频，至少一项。输出 24 fps 无声 MP4。
将 SSUI_H3_REF_MODEL 指向包含 transformer_ref、vae、scheduler、processor、text_encoder 的完整 BF16 模型目录，默认 models/MiniMax-H3-Ref2VA。
Dense 保留所有参考 token。CodecOPSD 启用 H.264 裁剪，可通过 SSUI_H3_REF_LORA 指定本地蒸馏 LoRA。两者使用 base 采样器、SDPA 和分块卸载，关闭 VLM 裁剪。
Windows ROCm 实测使用 Torch 2.9.1、Transformers 4.57.6、Diffusers 0.39.0 和 Radeon AI PRO R9700。mapped 模式只读映射 BF16 权重，逐层传输到 GPU，需约 144 GB 磁盘空间。512×320、22 帧、12 个采样网格点、单张白鞋参考图、无 LoRA 的CLI 对照结果如下。两轮使用同一参考图和种子 42，每种配置各跑一次，文件缓存及顺序会影响计时。优化前后每种模式的 MP4 逐字节相同。

| 模式 | 原始推理 | 优化后推理（含缓存准备） | 优化后进程总耗时 | 峰值分配变化 |
| --- | ---: | ---: | ---: | ---: |
| Dense | 1423.7 s | 122.5 s | 144.9 s | 12.6 → 21.1 GiB |
| CodecOPSD | 1299.9 s | 120.8 s | 143.9 s | 12.5 → 20.9 GiB |

大权重采用连续读取。无 LoRA 的 base 采样会按时间点预计算 AdaLN 投影，按可用显存和内存缓存 Transformer 块，未缓存的块按需读取。关闭 keep_alive 时，缓存限于单次去噪。Windows ROCm 还会检查系统显存计数器，无法读取时跳过额外显存缓存。

节点默认开启 keep_alive。同一执行器会保留最近一次生成的子进程、模型、参考素材和提示词编码及去噪权重缓存，空闲 120 秒后释放。可修改种子，仍会重新采样。更换输入内容、提示词、模型、LoRA、模式、尺寸、帧数或步数会重建进程。需要立即归还显存时，请在生成前关闭该开关。上述配置下通过节点连续运行 CodecOPSD，首次 139.2 秒，同种子 40.9 秒，换种子 40.7 秒，峰值分配 20.9 GiB。

Windows x64 在现有环境安装可选解码器（仅 CodecOPSD 需要）：

```powershell
.venv/Scripts/python.exe -m pip install --no-deps "https://github.com/Kiteretsu77/CodecOPSD/releases/download/v0.1.1/codecopsd_codec-0.1.0-cp310-abi3-win_amd64.whl#sha256=9f726ed61f1bed208e2574713d680a76ee59605ba8867a0411a47678e9affb33"
```

来源为 [CodecOPSD](https://github.com/Kiteretsu77/CodecOPSD/tree/2def493ed155260ed3340e5be4b9b963b2ea5efc) 的 Ref2VA 推理子集及 [Diffusers 0.43.0](https://github.com/huggingface/diffusers/tree/v0.43.0) 的 H3 模块，均适用 codecopsd_runtime/LICENSE。SSUI 修改了模块导入、裁剪开关、单设备执行和 Transformers 4.x 兼容逻辑。模型和原生解码器单独获取。
