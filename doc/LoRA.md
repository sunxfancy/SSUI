# LoRA 推理和复测

在模型加载器的 LoRA 区域选择已安装权重或填写执行器可访问的文件路径。点击“添加 LoRA”可叠加多个适配器，每项可单独调权、停用或删除。停用保留输入，空路径和零权重跳过加载。图像加载器按模型库记录的底模和 lora 标签筛选候选项，手填路径仍需要自行确认兼容性。

## 桌面图像生成与 LoRA 训练中心

在工作区的目录菜单中选择「新建 LoRA 训练配置」，或者从侧栏的学士帽图标新建。每个 `.loratrain` 文件都能打开独立的训练标签页。第一次保存可输入完整的新文件路径，也可留空后用系统对话框选择。配置为 JSON，文件类型是 `ssui.loratrain`，当前版本为 1。

1. 选择 SD1 或 SDXL 和本地 safetensors 底模，填写唯一的输出名称与触发词。已有同名权重或预览时请换名。
2. 选择目录后点「读取数据集」。程序读取该目录下 PNG、JPEG 和 WebP 图片及同名 UTF-8 文本。编辑单张描述或批量追加标签后保存配置。目录导入的图片按路径引用，拖入的图片嵌入配置。分享配置前应检查其中的图片和路径。
3. 设置步数、秩、分辨率、学习率、随机种子和中间保存间隔。间隔为 0 时关闭周期保存。可用「指定步暂停」安排在某一步暂停，也可以运行时选择「暂停」或「保存并中断」。这三种操作都在训练步边界保存可恢复的检查点。「继续」使用内存中的优化器，「保存并中断」会释放进程和显存。
4. 训练完成后点击「用于生成」，带入底模、LoRA 及触发词。中间权重按钮也能带入生成页。点击侧栏的图像图标可单独打开生成页。模型库支持搜索、收藏、最近使用和下载入口，触发词按钮会把词追加到正向提示词。
5. 在「结构与参考」中添加 ControlNet 或 IP。每项可调整权重和生效区间，开始比例必须小于结束比例。ControlNet 支持原图和 Canny，IP 还需本地 CLIP Vision 编码器目录。选择本地参考图片，或在「从画布导入」中打开 .canvas 文件，选好图层后回到生成页点击「画布当前图层」。图层按点击时的内容取快照，修改后需再次导入。

同一服务一次执行一个 Studio 作业。默认输出根目录为 `SSUI_MODEL_DIR`，未设置时为服务工作目录下的 `models`。最终权重和预览在 `lora` 下，生成图、检查点和日志在 `.studio/<任务 ID>` 下。删除任务目录会让对应历史记录失效。

### 关闭应用后续训

1. 先保存 `.loratrain`，设置正数的保存间隔，或者在退出前点击「保存并中断」，等到「从第 N 步续训」出现。直接退出或进程意外中止时，只能保证恢复到已完整写入的检查点。
2. 重启应用后打开原配置，选择运行历史中的任务，点击「从第 N 步续训」。新任务从 N + 1 开始，沿用之前的损失记录。训练步数是总步数。已生成同名最终权重时需另取输出名称。
3. 保持模型、数据集内容及顺序、标注、触发词、种子、分辨率、学习率和秩一致。服务会校验这些输入。保持模型目录、配置文件路径和应用本机历史不变，避免找不到原记录。
4. 每次保存会产生一份推理用权重和一份包含参数、AdamW 动量、步数、随机数状态与损失的 `N.resume.safetensors`。续训由任务 ID 和步数定位。不要把恢复文件当成普通 LoRA 导入。旧版只包含权重的检查点无法还原优化器状态。

### 桌面验收

运行 `yarn test:studio` 和 `yarn test:desktop` 检查服务校验和配置解析。对启动了本机 WebView2 调试端口的独立测试实例，设置 `STUDIO_CDP` 为该实例的本机 HTTP 地址、`SSUI_SD1_CHECKPOINT` 为底模路径，再运行 `yarn test:studio-gui`。设置 `STUDIO_XL=1` 切换到 SDXL，设置 `STUDIO_CANVAS=1` 单独测试图层。测试依赖本地模型和已准备的灯塔数据，目录布局见 [GUI 用例](../tests/studio-gui.cjs)。调试端口只在验收期间开启。模型不随安装包分发。

## 工作流

- SD1、SDXL、FLUX 可在模型加载时添加，也可通过对应的 MergeLora 节点把适配器追加到新分支。桌面 txt2imgWithLora 的第一张图沿用输入模型，第二张图追加列表并复用采样参数。需要纯底模对比时，请保持输入模型的 LoRA 区为空。
- FLUX.2 Klein 使用 Diffusers 命名适配器。Wan 2.2 A14B 的高噪声与低噪声列表互相独立。Qwen Image 和 Wan 的 DiT 路径在写入前检查整组目标层与形状。
- examples/advance/workflow-video-local.py 的两个 LTX 入口可传入 LTXAdapters.load(...)。独立的 LTX 环境需要能读取相同的权重文件。每个适配器对应一组 --lora 文件 权重 参数。
- 文本模型填写 PEFT 目录或仓库 ID。多项时，前面的适配器依次合并到本次加载的模型，最后一项保持挂载。DoRA 只接受权重 1。需要修改权重时重新执行加载器。
- 旧版路径字符串和标量权重继续有效。多项使用等长数组，单个标量权重可应用于整个路径列表。加载时请为每个文件提供有限数值。

```python
model = SDXLModel.load(
    path="models/base.safetensors",
    lora_path=["models/style.safetensors", "models/detail.safetensors"],
    lora_weight=[0.65, -0.2],
)
```

## Windows 本地测试

```powershell
$env:PYTHONUTF8 = '1'
$env:SSUI_BLENDER_HEADLESS_CPU_RENDER = '1'
yarn test
yarn test:components
yarn build:components
$env:SSUI_SD1_CHECKPOINT = 'D:\models\sd1.safetensors'
yarn test_on model.lora_inference_test
```

最后一个测试单独运行，使用本地 SD1 权重、固定种子和可复现的随机 rank-4 测试适配器。它运行桌面模板并检查输出变化与恢复，产物位于 build/lora-comparison。测试用权重只检查数值效果，不能用于评价训练质量。其他模型的组件、参数传递及小模型测试不代表完整生成验收。

## SD1 和 SDXL 训练

在图像生成模板或 examples/basic 下打开 workflow-sd1.py 或 workflow-sdxl.py，选择 trainLora。使用无 LoRA、未量化的底模。输入执行器可访问的图片目录、名称和触发词。每张 PNG、JPG、JPEG 或 WebP 可配同名 UTF-8 文本。例如 lighthouse.png 配 lighthouse.txt，描述写 lighthouse on a cliff，触发词填写 coaststyle。图片会按中心裁剪为正方形。选择与训练数据相符的尺寸，支持 256 至 1024 之间 64 的倍数。

Trainer 冻结底模，训练 UNet 交叉注意力的 Q、K、V 和输出投影。每步使用一个样本，按种子打乱后循环。默认 100 步、rank 4、学习率 0.0001、512 像素。训练任务会暂存编码后的样本，内存随样本数增长。不包含文本编码器微调、断点续训或 FLUX 训练。

权重保存到执行器 SSUI_MODEL_DIR 下的 lora 子目录，未设置时为当前目录的 models/lora。名称只接受字母、数字、下划线和短横线。已存在同名权重或预览会拒绝覆盖。导出后用底模重新加载适配器，使用触发词和一条训练描述采样 12 步，写入同名 .preview.png 并返回图像。预览阶段如果失败，可检查日志中的 Saved LoRA 路径，权重在预览前写入。

## 预览和触发词

服务端和执行器应使用相同的 SSUI_MODEL_DIR 并能读取同一份文件。重新打开模型加载器可看到训练结果。选择匹配底模的已安装 LoRA 后，可查看预览、rank、步数并点击触发词复制。高频训练标签单列显示，不能据此推断训练者指定的触发词。直接粘贴任意路径不会让服务端读取未登记的文件。

支持同名 .preview.png、.preview.jpg、.png、.jpg、.jpeg 和 .webp 图片，读取 safetensors 的 modelspec.trigger_phrase、trigger_words、trigger_word、ss_trigger_words 和同名 .civitai.info 的 trainedWords。模型库额外识别 lora 子目录下带 ss_base_model_version 标记的 sd-1、sdxl、flux、flux-2 文件。

## 条件控制

- txt2imgWithControlNet 加载匹配的控制模型与图片。原始照片用于 Canny 时选择 Canny 边缘。已预处理的深度、姿态或轮廓图选择原始控制图。提供缩放、裁剪、填充和简单缩放。SD 支持控制模式，FLUX InstantX 可填 VAE 及模式编号。
- txt2imgWithRef 需要参考图、IP-Adapter 的 .safetensors 文件和匹配的 CLIP Vision 目录。目录需包含 config.json 和视觉编码器 safetensors。SD1 工作流返回原图和参考图引导结果。FLUX 使用 XLabs 和 CLIP-L。
- txt2imgControlled 同时使用两个条件。基础模型仍可选多个 LoRA。权重和采样生效区间分别配置，区间满足 0 ≤ 开始 < 结束 ≤ 1。

## 真实权重复测

运行前准备参考图和本地 SD1 模型。各模型的相对文件布局见 tests/model/adapter_real_test.py。在 build/adapter-models 下保留发布者和仓库两级目录。测试不自动下载大型权重。FLUX 测试执行 XLabs 控制网前向和 IP-Adapter 图像投影、注意力前向，使用合成的主干输入。

- [SDXL Base 1.0](https://huggingface.co/stabilityai/stable-diffusion-xl-base-1.0)
- [SD1 Canny](https://huggingface.co/lllyasviel/control_v11p_sd15_canny) 和 [SDXL Canny](https://huggingface.co/diffusers/controlnet-canny-sdxl-1.0)，使用 config.json 及 fp16 safetensors。
- [IP-Adapter](https://huggingface.co/h94/IP-Adapter)，使用 models/image_encoder、models/ip-adapter_sd15.safetensors、sdxl_models/ip-adapter_sdxl_vit-h.safetensors。
- [XLabs Canny](https://huggingface.co/XLabs-AI/flux-controlnet-canny-v3)、[XLabs IP-Adapter](https://huggingface.co/XLabs-AI/flux-ip-adapter)、[CLIP-L](https://huggingface.co/openai/clip-vit-large-patch14)。

```powershell
$env:PYTHONUTF8 = '1'
$env:MIOPEN_FIND_MODE = 'FAST'
$env:SSUI_SD1_CHECKPOINT = 'D:\models\sd1.safetensors'
$env:SSUI_ADAPTER_REFERENCE = 'D:\images\lighthouse.png'
$env:ADAPTER_STEPS = '64'
$env:TRAIN_SIZE = '512'
$env:ADAPTER_SIZE = '512'
yarn test_on model.adapter_real_test.AdapterReal.test_sd1
$env:ADAPTER_SIZE = '768'
yarn test_on model.adapter_real_test.AdapterReal.test_sdxl
yarn test_on model.adapter_real_test.AdapterReal.test_flux_blocks
```

实测脚本使用单张图片和固定灯塔描述，输出 build/adapter-real/SD1 与 SDXL 下的图、权重和预览。仅用于验证参数和数据流。自有数据集请在 trainLora 中填写对应内容。请遵守各模型及训练图片的使用许可。
