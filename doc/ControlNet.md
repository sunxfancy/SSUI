# ControlNet 图像工作流

## 模型选择

在 examples/basic 中打开与基础模型匹配的脚本。每路选择控制模型、上传参考图并选择预处理方式。已经生成的控制图选择原图。使用“添加 ControlNet”叠加条件。每路可单独设置缩放、权重、生效起点和终点。起点和终点按去噪总步数的比例填写，起点必须小于终点。

| 文件 | 函数 | 输入 |
| --- | --- | --- |
| workflow-sd1.py | txt2imgWithControlNet | SD1.5 主模型与同系列 ControlNet |
| workflow-sdxl.py | txt2imgWithControlNet | SDXL 主模型与 SDXL ControlNet |
| workflow-flux.py | txt2imgWithControlNet | FLUX.1 与 XLabs 或 InstantX，后者需 VAE |
| workflow-controlnet.py | sd35ControlNet | SD3.5 Large 的 Diffusers 目录与对应的 Large 控制模型目录 |
| workflow-controlnet.py | qwenImageControlNet | Qwen Image 的 Diffusers 目录与 InstantX Union 目录 |

后两项需要本地完整主模型目录，包括 model_index.json、文本编码器、分词器、VAE、调度器、Transformer 和权重。控制目录应包含 config.json 和 Diffusers 格式的 safetensors。Qwen 各路共享第一路的 Union 权重，图像与强度独立设置。SD3.5 各路可指定不同的兼容控制模型。模型目录在执行器所在机器解析。CPU 卸载可以减少显存需求，仍需足够的主机内存。

Qwen Image 支持在主模型目录之外指定单独的 Transformer GGUF 文件。此时无需下载原版 Transformer 权重分片，仍需保留 transformer/config.json、model_index.json、scheduler、text_encoder、tokenizer 和 vae。使用与 Diffusers 参数名兼容的 Qwen Image 文生图 GGUF。这个选项不量化文本编码器或 Union 控制网络。

Windows ROCm 使用 Qwen Image GGUF 时，生成任务默认在独立 Python 进程中运行。执行器通过标准输入发送参数，读取临时 PNG 后清理任务目录。每次生成都会重新加载权重，进程退出后系统回收推理内存。此方式降低任务结束后的内存占用，仍需为推理峰值预留足够空间。调试进程内加载时可设置 `SSUI_QWEN_IN_PROCESS=1`。

## 预处理与离线使用

预处理在 CPU 执行。预览与执行器各自缓存使用过的预处理模型。服务器和执行器分开部署时都需要访问对应文件。优先查找 SSUI_MODEL_DIR 和仓库 models 目录，再使用 Hugging Face 缓存或下载。设置 HF_HUB_OFFLINE=1 可禁止联网。

| 预处理 | 本地相对目录 | 文件 |
| --- | --- | --- |
| OpenPose 身体或全身含手脸 | yzd-v/DWPose | yolox_l.onnx、dw-ll_ucoco_384.onnx |
| Depth | depth-anything/Depth-Anything-V2-Small-hf | config.json、preprocessor_config.json、model.safetensors |
| HED | lllyasviel/Annotators | ControlNetHED.pth |

预处理器可跨架构复用，但控制网络需要与主模型和控制图语义匹配。只需保留人物动作时优先选择 OpenPose。加入 Depth 可进一步约束场景空间。HED 会保留背景物体轮廓，换背景时可降低权重或提前结束控制。SDXL DexiNed 与 HED 都输出软边缘，两者的响应分布有差异。

## 验证

在根目录运行 yarn test_on controlnet_test 和 yarn test:components ControlNetLoader。以下测试均使用 yarn test_on model.control_real_test.类名 单独运行。

- TinyControlNetworks 使用随机小模型和合成文本嵌入验证两类网络的本地载入、双路去噪和解码。
- DiffusersControlReal 读取 SSUI_DIFFUSERS_CONTROL 目录中的真实 SD3.5 Depth 或 Qwen Union 权重，用两种合成条件检查残差变化，不需要主模型。
- 重复加载回归使用下述相同环境变量，运行 `yarn test_on model.control_real_test.QwenControlReal.test_reload`。同一执行器按单路、三路、单路各执行一次完整加载与两步采样，记录任务结束后的 PID、显存分配量、驻留内存及 Windows 私有提交量。隔离模式检查执行器私有提交量相对初始值的增量低于 2 GiB。
- 设置 `SSUI_MODEL_DIR` 为包含 `Qwen/Qwen-Image` 和 `InstantX/Qwen-Image-ControlNet-Union` 的目录，`SSUI_QWEN_GGUF` 为 Transformer 文件路径，`SSUI_ADAPTER_REFERENCE` 为人物参考图路径。执行 `yarn test_on model.control_real_test.QwenControlReal.test_single` 和 `yarn test_on model.control_real_test.QwenControlReal.test_stack`，在 `output/cn/cross/qwen` 生成七组 512 × 512 对照。基线使用零控制强度。各组固定初始噪声，控制图的 VAE 采样使用独立随机序列。
- ControlAnnotatorReal 读取 SSUI_CONTROL_REFERENCE 指定的人物图片，检查四种预览与推理结果一致。
- CrossModelControl 读取 SSUI_CONTROL_MATRIX 指向的 JSON 文件。以下示例使用本地 SD1.5 权重。替换路径后可加上更多控制条件和组合。

~~~json
{
  "family": "SD1",
  "checkpoint": "models/base.safetensors",
  "output": "output/comparison",
  "reference": "input/person.png",
  "prompt": "a woman in a red jacket",
  "negative": "blurry",
  "size": 512,
  "steps": 30,
  "seed": 72015,
  "scheduler": "ddim",
  "CFG": 7.5,
  "controls": {
    "pose": {"path": "models/lllyasviel/control_v11p_sd15_openpose", "weight": 0.9, "preprocess": "openpose"},
    "depth": {"path": "models/lllyasviel/control_v11f1p_sd15_depth", "weight": 0.55, "preprocess": "depth"}
  },
  "runs": {"base": [], "pose": ["pose"], "combined": ["pose", "depth"]}
}
~~~
