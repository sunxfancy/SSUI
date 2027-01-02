# BvhMesh image to mesh / 单图生成网格

Use the SSUI 3D Python environment with a working GPU PyTorch build. Keep the upstream checkout separate because both projects provide trellis2. Use weights under their respective licenses.

使用已有 GPU 版 PyTorch 的 SSUI 3D Python 环境。上游和 SSUI 均提供 trellis2，请单独检出上游仓库。各模型需遵守对应许可。

~~~powershell
git clone https://github.com/sig-pku/BvhMesh.git BvhMesh
git -C BvhMesh checkout 34c8de5e15c702060032aa3637daa00f9adcbac9
python -m pip install --target models/BvhMesh/deps --no-deps ocnn==2.3.3 thsolver==1.2.1 yacs==0.1.8 easydict==1.15 igraph==1.0.0 texttable==1.7.7 tensorboard==2.22.0 tensorboard-data-server==0.7.2 absl-py==2.5.1 markdown==3.11.5 grpcio==1.86.1 werkzeug==3.1.9
hf download wst2001/BvhMesh --revision dcdc1ea18e60460a46246e396f593c2093173846 --include "image_to_mesh/*" "ss_vae/ss_vae_decoder.pt" "octbvh_vae/*" "edgematch/*" --local-dir models/BvhMesh/checkpoints
hf download camenduru/dinov3-vitl16-pretrain-lvd1689m --revision 3c276edd87d6f6e569ff0c4400e086807d0f3881 --include config.json model.safetensors --local-dir models/BvhMesh/dino
python scripts/bvhmesh_pack.py models/BvhMesh
$env:PYTHONPATH="extensions/3D-Model"
~~~

On Windows HIP the optional pack step stores BF16 block matrices alongside the original flows to reduce peak host memory. Repack after replacing weights. This assumes the other Python dependencies from upstream requirements are available. DINOv3 may require access approval. The local run used the Pixal3D default source camenduru/dinov3-vitl16-pretrain-lvd1689m. Prefer an RGBA subject with a transparent background to skip rembg downloads.

Windows HIP 可选用打包步骤，将 BF16 块矩阵另存到原始权重旁，降低主机内存峰值。更换权重后请重新打包。以上命令假设已安装上游 requirements 中其余所需的 Python 依赖。DINOv3 可能需要申请访问。本机使用 Pixal3D 默认来源 camenduru/dinov3-vitl16-pretrain-lvd1689m。建议使用透明背景 RGBA 图像，避免 rembg 额外下载。

~~~python
from PIL import Image
from ssui_3dmodel.BvhMesh import BvhMeshModel

model = BvhMeshModel.load("BvhMesh", "models/BvhMesh")
with Image.open("BvhMesh/assets/examples/images/chair.png") as image:
    mesh = model.generate(image, "output/chair", seed=42, steps=25)
~~~

The workflow in examples/advance/workflow-bvhmesh.py returns an in-memory SSUI Mesh. The Python call above also keeps mesh.obj, mesh.glb and report.json. Give each concurrent run a separate output folder. Topology counts describe the stitched mesh before export. Open boundaries are reported without automatic repair.

examples/advance/workflow-bvhmesh.py 返回内存中的 SSUI Mesh。上述 Python 调用额外保留 mesh.obj、mesh.glb 和 report.json。并发运行请使用独立输出目录。拓扑统计针对导出前的缝合网格，记录开放边界且不自动修补。

## ROCm

PyTorch on HIP exposes the cuda API. Dense attention uses SDPA. The worker maps the three sparse FlashAttention calls to per-sequence SDPA on HIP. Windows HIP loads the two flow models sequentially with BF16 transformer blocks. O-CNN uses block_gemm via OCNN_DISABLE_TRITON=1 to avoid Triton autotuner incompatibility. This path needs neither a CUDA FlashAttention wheel nor a rasterizer. CuMesh, FlexGEMM and o-voxel do not implement the variable-length attention interface. No training or rendering support is implied.

HIP 版 PyTorch 沿用 cuda 接口。稠密注意力采用 SDPA，独立进程将三种稀疏 FlashAttention 调用映射到逐序列 SDPA。Windows HIP 分阶段加载两个流模型，Transformer 块使用 BF16。O-CNN 通过 OCNN_DISABLE_TRITON=1 选择 block_gemm，解决 Triton 自动调优器不兼容问题。此路径无需 CUDA FlashAttention 或光栅化器。CuMesh、FlexGEMM 和 o-voxel 均不提供所需的变长注意力接口。范围仅限推理。

## Validation / 验证

~~~powershell
yarn test --test bvhmesh_test
blender -b --factory-startup --python-exit-code 1 -P scripts/bvhmesh_blender_check.py -- output/chair
eve asset import output/chair/mesh.glb --from gltf --out output/chair/mesh.eva --package-id 79ebbe5f-112a-4f9c-969c-c233113f91a4 --name BvhChair --version 1.0.0
eve asset validate output/chair/mesh.eva
~~~

### Local measurement / 本地实测

Windows, Radeon AI PRO R9700, PyTorch 2.9.1+rocm7.2.1, chair.png, seed 42, 25 + 25 steps, packed BF16, staged loading. Two SSUI Python runs took 28.35 and 28.22 s for generation, plus 8.94 and 8.89 s for loading. Synchronized timings exclude interpreter startup, imports and export. PyTorch peak allocated/reserved memory including loading was 6.36/6.74 GiB. No RTX measurement.

Windows 本地 R9700 使用上述环境、官方椅子示例、种子 42、两阶段各 25 步和 BF16 打包权重。两次 SSUI Python 生成分别耗时 28.35 和 28.22 秒，加载另计 8.94 和 8.89 秒。同步计时排除解释器启动、导入和导出。含加载的 PyTorch 分配与保留峰值分别为 6.36 和 6.74 GiB。未实测 RTX。

The Y-up exports have 1,212 vertices and 2,145 triangles, consistent winding, 283 boundary edges and zero non-manifold edges, duplicate or degenerate faces. The mesh is open. Blender 4.3.2 imported both files with matching world bounds. EVEngine converted GLB to EVMESH and validated the EVA package. See the runtime check below.

Y 轴向上的导出结果含 1,212 个顶点、2,145 个三角面，绕序一致，283 条边界边，无非流形边、重复面或退化面，网格不封闭。Blender 4.3.2 导入两种格式后的世界空间尺寸一致。EVEngine 成功将 GLB 转为 EVMESH 并验证 EVA 包。运行时渲染结果见下文。

### Native executor / 原生执行器

Use the project Python 3.12 environment. Tested with torchvision 0.24.1+rocm7.2.1, transformers 4.57.6, numpy 1.26.4, trimesh 4.12.2 and triton-windows 3.1.0.post17. Set both directories on the executor host before startup. Only point them at trusted local code and dependencies. The workflow takes an image, seed and steps. Preserve alpha with LoadPixal3DImage. The test runs the sandboxed Executor prepare and execute passes in process, including the GLB and JSON preview writer. It does not exercise HTTP, scheduling or the desktop UI.

使用项目 Python 3.12 环境和上述依赖版本。启动执行器前在本机指定两个目录，仅使用可信本地源码和依赖。工作流接收图片、种子和步数，使用 LoadPixal3DImage 保留透明通道。测试在进程内调用原生 Executor 的沙箱准备和执行流程，包含 GLB 和 JSON 预览写入，未覆盖 HTTP、调度器和桌面界面。

~~~powershell
$env:SSUI_BVHMESH_SOURCE = (Resolve-Path BvhMesh).Path
$env:SSUI_BVHMESH_MODELS = (Resolve-Path models/BvhMesh).Path
$env:HF_HUB_OFFLINE = "1"
$env:SSUI_BVHMESH_REAL = "1"
# Optional reference from the Python example / 可选的 Python 示例参考资产
$env:SSUI_BVHMESH_REFERENCE = (Resolve-Path output/chair/mesh.glb).Path
yarn test --test bvhmesh_test.BvhMeshTests.test_real_workflow
Remove-Item Env:SSUI_BVHMESH_REAL
~~~

Local paths were .venv/BvhMesh and D:/SSUI-BvhMesh. A single offline test took 53.22 s including startup and checks, with 6.58 s loading and 27.48 s generating. Peak allocation was 6.36 GiB. The HIP adapter counted 2,640 sparse SDPA calls. O-CNN Triton was disabled. The initial sparse backend banner names the upstream FlashAttention interface. The worker implements that interface with SDPA. All triangle indices matched the reference and the maximum absolute vertex difference was 5.37e-7 or less.

本机路径为 .venv/BvhMesh 和 D:/SSUI-BvhMesh。单次离线测试含启动与核对共 53.22 秒，其中加载 6.58 秒、生成 27.48 秒，分配峰值 6.36 GiB。HIP 适配器记录了 2,640 次稀疏 SDPA 调用，已禁用 O-CNN Triton。启动日志中的 FlashAttention 是上游接口名，工作进程用 SDPA 实现该接口。全部三角面索引一致，顶点最大绝对偏差不超过 5.37e-7。

### Cache and licenses / 缓存与许可

The five checkpoint SHA-256 values and the DINOv3 safetensors SHA-256 matched the pinned downloads. DINOv3 config.json matched Git blob ab2a8b183fd4fd5213e9898a7f499c7c857b1a86. To repeat the check against local HF metadata, use the following command before packing. Missing or empty files fail before inference. Repack stale BF16 files. Worker errors include the exit code and stderr tail.

五个检查点及 DINOv3 safetensors 的 SHA-256 均匹配固定版本下载记录，配置文件匹配上述 Git 对象。打包前可用以下命令与本地 HF 下载记录复核。缺失或空文件在推理前报错。BF16 文件过期时需重新打包。工作进程错误包含退出码与标准错误末尾信息。

~~~powershell
foreach ($name in 'image_to_mesh/ss_flow.pt','image_to_mesh/slat_flow.pt','ss_vae/ss_vae_decoder.pt','octbvh_vae/octbvh_vae.pth','edgematch/edgematch.pth','model.safetensors','config.json') {
    $base = if ($name.Contains('/')) { 'checkpoints' } else { 'dino' }
    $dir = Join-Path $env:SSUI_BVHMESH_MODELS $base
    $expected = (Get-Content "$dir/.cache/huggingface/download/$name.metadata" -ErrorAction Stop)[1]
    $actual = if ($name -eq 'config.json') { git hash-object "$dir/$name" } else { (Get-FileHash "$dir/$name" -ErrorAction Stop).Hash }
    if (!$actual -or $actual -ne $expected) { throw "Mismatch $name" }
}
~~~

[BvhMesh source](https://github.com/sig-pku/BvhMesh/blob/34c8de5e15c702060032aa3637daa00f9adcbac9/LICENSE) and [BvhMesh model card](https://huggingface.co/wst2001/BvhMesh/tree/dcdc1ea18e60460a46246e396f593c2093173846) specify MIT. [DINOv3 license](https://huggingface.co/camenduru/dinov3-vitl16-pretrain-lvd1689m/blob/3c276edd87d6f6e569ff0c4400e086807d0f3881/LICENSE.md) applies separately. Review it before use or redistribution. This integration does not bundle weights or third-party code.

BvhMesh 源码与模型卡标明 MIT，DINOv3 另有独立许可，使用或再分发前请阅读以上条款。本集成不打包模型权重或第三方源码。

### EVEngine runtime / EVEngine 运行时

~~~powershell
./scripts/bvhmesh_eve/capture.ps1 -MeshPath output/chair/mesh.glb
~~~

EVEngine v0.6.0 (8608b0e3f6d2+dirty), Vulkan on R9700. The command creates a temporary example, loads the GLB with model3d, captures after readback warmup, prints the PNG path and closes its process. Identity transform, Y up, dimensions 1.14495 × 1.99652 × 1.10638 engine units. The chair is fully in frame with visible seat seams. EVA was checked with the asset validator only.

EVEngine v0.6.0 在 R9700 上使用 Vulkan。命令创建独立临时示例，通过 model3d 加载 GLB，等待读回就绪后截图，打印 PNG 路径并关闭示例进程。未施加额外变换，Y 轴朝上，世界尺寸为 1.14495 × 1.99652 × 1.10638 引擎单位。椅子完整入镜，座面可见接缝。EVA 仅通过资产校验器验证。

### Functional UI / 操作界面

Open examples/advance/workflow-bvhmesh.py in SSUI and select img2mesh_bvhmesh. Upload a PNG, pick a project image or use the canvas. All three input tabs preserve transparency. The uploader is selected by default unless the UI has a saved selection. Expand Advanced Parameters to change seed and steps (1–100). Run once and use MeshArtifact to rotate or zoom the preview, inspect triangle counts, boundary warnings and GPU metrics, and download GLB, OBJ or JSON. GLBPreview provides a second viewer. The model directory is configured on the executor, never sent in the task.

在 SSUI 打开 examples/advance/workflow-bvhmesh.py，选择 img2mesh_bvhmesh。可上传 PNG、选择项目图片或使用画布，三个入口均保留透明通道。无已保存选择时默认显示上传页。在“高级参数”中调整种子和采样步数（1–100）。运行后在 MeshArtifact 拖动旋转、缩放预览，查看三角面数量、边界警告和 GPU 指标，下载 GLB、OBJ 或 JSON。也可使用 GLBPreview 查看模型。模型目录由执行器本地配置，任务不传入目录。

~~~powershell
yarn --cwd frontend/ssui_components test --runInBand BvhMesh Pixal3DLoader CoreComponents
yarn --cwd frontend/ssui_components build
yarn --cwd frontend/functional_ui test BvhMesh
yarn --cwd frontend/functional_ui build
~~~
