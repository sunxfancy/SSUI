# CosyVoice2

Voice 使用仓库内的 `vendor/cosyvoice` 与 `vendor/matcha`，Python 依赖统一由根目录
`dependencies/dependencies.yaml` 声明，并生成各平台 requirements、lock 和依赖图。
无需进入 Voice 目录另建 venv，也不要安装上游训练 requirements 覆盖 SSUI 的 Torch。

macOS 上 Pynini 2.1.7 没有 PyPI wheel，需要 OpenFst 1.8.4 的 GRM 头文件和动态库。
根目录安装器与 Mac CI 会通过 Homebrew 安装并检查该前置库，并传入编译器/链接器路径；
因此 Mac 开发环境需要先安装 Homebrew。锁文件解析与安装均沿用
`dependencies/build-constraints.txt` 的隔离构建约束，避免 Whisper 构建时丢失 `pkg_resources`。
Intel CI 使用验证后的原生 PyTorch wheel 解析完整锁，并将该锁交给后续完整安装与运行检查。

Linux ARM64 同样需要源码编译 Pynini。根目录安装器与 ARM64 验证流程通过
`dependencies/prepare_openfst.py` 准备 OpenFst 1.8.4 GRM，固定源码 SHA-256，SDK 安装到
`.build/native/openfst-1.8.4`，并为完整依赖安装提供头文件、链接和运行时库路径。
源码使用 [MacPorts 官方 distfile 镜像](https://distfiles-origin.macports.org/openfst/openfst-1.8.4.tar.gz)，
与上游原归档逐字节一致，保留原 SHA-256
`a8ebbb6f3d92d07e671500587472518cfc87cb79b9a654a5a8abb2d0eb298016`。
可用 `SSUI_OPENFST_ARCHIVE` 指向获准取得的本地源码归档，仍必须通过相同 SHA-256 校验。
源码下载拒绝访问或校验不符会直接失败，不回退到 HTTP、其他来源或不校验的归档。
Ubuntu CI 的 apt 更新在任一软件源失败时停止，不能以旧索引继续安装和掩盖网络故障。

## 从根目录运行

先按 SSUI 的标准流程安装对应运行时。Windows AMD 使用项目的 Windows x64 ROCm
配置和 ROCm PyTorch；`torch.cuda.is_available()` 在 ROCm 下也应为 `True`。
已有环境新增依赖后使用 `yarn install-requirements`，环境路径选择见
[`doc/DevelopmentEnvironments.md`](../../doc/DevelopmentEnvironments.md)。

```powershell
# 下载固定版本官方权重、参考音频，生成中文语音并检查 GPU 驻留和输出。
yarn probe:cosyvoice --download --require-rocm

# 使用本地模型与自己的参考音频；prompt-text 必须是参考音频的真实转写。
yarn probe:cosyvoice --require-rocm --model-dir 'D:/models/CosyVoice2-0.5B' --prompt 'D:/voice/reference.wav' --prompt-text '参考音频中说的原文。'

# 同一参考音色生成英文，不要求参考音频转写。
yarn probe:cosyvoice --download --require-rocm --cross-lingual --text 'Hello, welcome to speech synthesis.'
```

默认模型目录为根目录 `.build/models/CosyVoice2-0.5B`，输出为 `.build/cosyvoice/` 下的
`zero_shot.wav` 或 `cross_lingual.wav`，旁边的 JSON 保存设备、采样率、时长、耗时及幅度。
`--output-dir` 可更改输出目录。模型 revision 固定为
`eec1ae6c79877dbd9379285cf8789c9e0879293d`，下载仅包含推理必需文件，约 4.1 GB。
官方参考音频通过 SHA-256 校验。首次启动需要构建中英文文本规范化 FST 缓存。

探针默认使用 4 个 CPU 线程，支持 `--threads` 调整；缓存写入 `.build/`。
应用内的文本规范化缓存默认位于 `HF_HOME/ssui/cosyvoice2-tn-v1`（无 HF_HOME 时使用
`~/.cache/ssui/cosyvoice2-tn-v1`），可通过 `SSUI_COSYVOICE_TN_CACHE` 覆盖。

## SSUI 接口

```python
from ssui.base import Audio
from ssui_voice.Cosyvoice import CosyVoiceModel, GenVoice

model = CosyVoiceModel.load("D:/models/CosyVoice2-0.5B")
voice = GenVoice(
    config("Text to Speech"), model, "你好，欢迎使用语音合成。",
    Audio.load("D:/voice/reference.wav"),
    prompt_text="参考音频中说的原文。",
)
```

`use_zero_shot=True` 时必须同时提供参考音频和 `prompt_text`，或先通过
`model.getModel().add_zero_shot_spk(...)` 注册 `speaker_0` 等 speaker ID。
`use_zero_shot=False` 走跨语言模式，仍需要参考音频。
`zero_shot_prompt=False` 表示不读取传入音频，适用于已注册 speaker 的零样本模式。
生成器会拼接所有句子的音频，返回 24 kHz `Voice`。

## ROCm 路径与验证

2026-11-07 在 Windows、AMD Radeon AI PRO R9700、PyTorch `2.9.1+rocm7.2.1`
上完成真实权重验证：LLM、Flow、HiFT 均为 `cuda:0`（PyTorch 的 HIP 设备命名），
使用 FP32；ONNX 声纹与语音分词前处理使用 CPUExecutionProvider。
无需 NVIDIA CUDA、TensorRT、vLLM 或 FlashAttention。
SoundFile 负责文件解码，避免 torchaudio 2.9 的 TorchCodec 依赖。

中文输入“你好，这是使用 AMD 显卡生成的语音。欢迎使用语音合成。”生成约 6.68 秒音频；
中文参考音色生成英文“Hello, welcome to speech synthesis.”约 2.12 秒。
两份输出均通过有限值、非静音检查，并用 Whisper base 独立识别确认对应内容。
这些是本机功能验证，不代表其他 GPU 或平台已完成推理验收，也不代表实时速度。

```powershell
yarn test_on cosyvoice_adapter_test
yarn test_on cosyvoice_cache_test
$env:SSUI_RUN_MODEL_TESTS = '1'
$env:SSUI_COSYVOICE_REQUIRE_ROCM = '1'
yarn test_on model.cosyvoice_model_test
```

真实模型测试默认下载到配置的 `TEST_DATA_DIR/cosyvoice`，可设置
`SSUI_COSYVOICE_MODEL_DIR` 使用已有权重，`SSUI_COSYVOICE_PROMPT` 复用官方参考音频。
自定义参考转写请直接使用探针的 `--prompt-text`。

Intel macOS 锁文件已使用经过源码版本、架构和哈希验证的原生 PyTorch wheelhouse 完整解析。
后续刷新时，先取得项目要求的已验证 wheelhouse，设置 `SSUI_NATIVE_WHEELHOUSE`，再运行
`yarn update-lock:no-upgrade --target macosx-x86_64`。

上游：[CosyVoice](https://github.com/FunAudioLLM/CosyVoice)、
[CosyVoice2 权重](https://huggingface.co/FunAudioLLM/CosyVoice2-0.5B)。

# Fish Audio Drama 3

打开 [基础示例](../../examples/basic/workflow-drama3.py) 的 `drama3` 工作流，输入普通文本或分角色台词。普通文本自动加上角色 0，已有角色标签会原样保留。

```text
<|speaker:0|> 你听见了吗？
<|speaker:1|> 听见了，是雨声。
```

安装支持 Drama 3 的 [llama.cpp](https://github.com/ggml-org/llama.cpp/releases)（Windows AMD 可用 b13791 的 win-vulkan-x64）。保留随包动态库，将 `llama-tts` 加入 PATH，或解压到用户主目录下的 `.local/share/ssui/llama.cpp/`。环境变量 `SSUI_LLAMA_TTS` 可指定优先使用的可执行文件完整路径。

首次运行由 llama.cpp 下载并缓存 [GGUF 权重](https://huggingface.co/ggml-org/drama-3-GGUF/tree/main)。也可在启动 SSUI 前设置 `SSUI_DRAMA3_DIR` 指向本地目录，放入以下任一主文件及共用的 `mmproj-drama-3-BF16.gguf`（约 3.44 GB）。指定目录后缺文件会直接报错。

| quantization | 主文件 | 主文件大小 |
| --- | --- | --- |
| Q4_K_M（默认） | drama-3-Q4_K_M.gguf | 20.56 GB |
| Q8_0 | drama-3-Q8_0.gguf | 36.92 GB |
| BF16 | drama-3-BF16.gguf | 69.41 GB |

以上为磁盘大小。实际显存还取决于上下文和推理缓冲区。`gpu_layers` 默认 16 层，-1 使用 llama.cpp 自动分配，0 同时关闭配套模型的 GPU 卸载。上下文为 2048，`max_frames` 默认 256 帧，长台词建议分段以免截断。默认按次启动，连续配音可开启 `resident`。输出为 SSUI Voice，保留 WAV 采样率。

运行 `yarn test --test drama3_test` 检查接口。真实合成测试需设置 `SSUI_RUN_MODEL_TESTS=1` 和 `SSUI_LLAMA_TTS`，然后运行 `yarn test --test model.drama3_model_test`。设置 `SSUI_MODEL_OUTPUT_DIR` 可保留 `drama3/dialogue.wav`。

### Drama 3 资源配置

`placement` 默认 `layers`，按 `gpu_layers` 分层，批次和微批次均为 128。另两种模式会覆盖 `gpu_layers`，将其余可卸载的计算放到 GPU，适用于支持 MoE 参数的 llama-tts。

- `cpu_moe_all` 将全部专家权重留在 CPU，优先节省显存。
- `cpu_moe_32` 将前 32 层的专家权重留在 CPU，可在显存充足时尝试。

切换模式即使固定 seed 也可能改变声音、语速和时长。真实测试可通过 `SSUI_DRAMA3_PLACEMENT` 指定模式。模型仍按次加载，内存映射文件也会占用系统缓存。

### 连续配音

开启 `resident` 后，同一 Python 执行进程通过仅监听 127.0.0.1 的 llama-server 复用模型。需要支持 /v1/audio/speech 的版本（已测 b13791），可用 `SSUI_LLAMA_SERVER` 指定完整路径。也可与 llama-tts 放在同一目录。服务使用随机端口和临时密钥，一次处理一个请求。

切换权重或有效卸载参数时自动重载。改变文本、种子、帧数无需重载。空闲 5 分钟、执行进程正常退出或关闭开关后再次生成时释放。不同执行进程之间不共享。可在 Python 中调用 `from ssui_voice._resident import resident` 后执行 `resident.close()` 立即释放。

复测时沿用真实合成测试环境，将 `SSUI_DRAMA3_BENCH` 分别设为 `resident` 和 `oneshot`，运行 `yarn test --test model.drama3_model_test.Drama3ModelTest.test_consecutive`。测试使用 Q4_K_M 和 cpu_moe_all，输出三段不同对白并重复首段。两轮应使用不同的 SSUI_MODEL_OUTPUT_DIR。

常驻时可开启 `reuse_audio`（默认关闭），用于修改部分对白后重新生成。同一模型实例中，脚本、固定种子和帧数上限一致时直接复用 WAV。随机种子 -1 和 4294967295 跳过缓存。内存缓存最多保留 32 MiB 音频，优先淘汰最近最少使用的条目。关闭复用后再次生成、模型重载或服务退出会清空缓存。对照测试可设置 `SSUI_DRAMA3_REUSE=1`，第四段会复用第一段，计时不代表推理速度。

### 流式对白与专家分配

在工作流中打开 `stream_playback`，即可在 **执行器所在机器** 的默认音频设备上边生成边播放（需要 sounddevice）。开关默认关闭。播放和回调都自动使用常驻服务、绕过音频复用，并保留完整 Voice 返回值。远程执行时，声音不会自动转发到浏览器。Python 也可以直接消费音频块：

```python
from ssui import SSUIConfig
from ssui_voice.Drama3 import GenDrama3

config = SSUIConfig()("Drama 3")
config["placement"] = "hybrid"
config["cpu_expert_layers"] = 32

def consume(pcm, rate):
    # 每块是单声道小端有符号 16 位 PCM，不带 WAV 头
    print(len(pcm) // 2, "samples at", rate, "Hz")

voice = GenDrama3(config, "<|speaker:0|> 你好。", on_pcm=consume)
```

`on_pcm` 优先于本地播放，回调在读取线程执行，应快速返回。使用 `hybrid` 时，`cpu_expert_layers` 控制前多少层的专家权重留在 CPU，剩余层交给 GPU。数值越低，通常越占显存。设为 0 会请求全 GPU 卸载。该模式覆盖 `gpu_layers`，调整参数会重启服务。

在连续配音测试环境中设置 `SSUI_DRAMA3_BENCH=resident`、`SSUI_DRAMA3_STREAM=1`、`SSUI_DRAMA3_PLACEMENT=hybrid` 和 `SSUI_DRAMA3_CPU_LAYERS=32`。首包从调用开始计至收到第一块 PCM，包含首轮模型加载，不含声卡延迟。stall 是首块立即起播时按到达时间估算的累计断流秒数。回调块按最多 1024 个采样拆分，数量不代表模型生成批次。

本地播放默认先积累 `prebuffer_ms=400` 毫秒的音频，可在 0～2000 毫秒之间调节。回调不做起播缓冲。连续测试最后追加六句长对白，`buffered_start` 与 `buffered_stall` 是按 400 毫秒预缓冲估算的起播时间及断流时间，未计入实际设备延迟。

Windows R9700 Vulkan b13791、Q4_K_M 实测，追求低延迟可使用 `placement=hybrid`、`cpu_expert_layers=0`，进程专用显存采样峰值约 25.5 GiB，短句热启动首包约 0.40 秒。4 层时约 23.0 GiB 和 0.53 秒。为其他任务留更多显存可从 `placement=hybrid`、`cpu_expert_layers=8` 开始（本次进程专用显存峰值采样约 22.3 GiB）。显存紧张可调到 16（约 18.9 GiB）。两种配置热启动均能以快于实时的速度合成本次测试对白。不同卸载配置会改变音频内容和时长，数值不代表最低硬件要求。

低延迟调试时可设置 `SSUI_DRAMA3_PREBUFFER_MS=200` 更改测试的起播估算。每段输出旁的 JSON 记录各块的 [到达时间, 音频时长]（秒），可重算不同缓冲值。本机 8 层配置的三条热启动短句，200 毫秒缓冲的估算起播为 0.83～0.86 秒，400 毫秒为 0.98～1.01 秒。其他 GPU 任务会造成抖动，因此保留 400 毫秒默认值。若显存竞争导致数据进入共享内存，优先增加 CPU 专家层数或错开任务。

### 自动显存分配、预热与分句

- Q4_K_M 可选 `placement=auto`。首次加载时查看 llama.cpp 第一张设备的可用显存，Windows 同时按系统适配器中最大的专用显存占用保守估算。可用空间达到 30000、28000、26000、22500、15500、11500 MiB 时依次选前 0、4、8、16、32 层或全部专家留在 CPU。低于最低档或探测失败会提示手动选择。档位按本机 Vulkan 实测预留余量，不保证适用于所有设备。模型常驻期间不动态迁移，外部负载变化时可先释放模型再加载。
- 在基础示例中先运行 `warmup_drama3`，再在同一执行进程和相同模型配置中运行 `drama3`。预热会实际合成一小段测试对白（不播放、不写入音频缓存），消耗一次启动时间。Python 中可调用 `GenDrama3(config, "", warmup_only=True)`。预热后同一配置启用常驻。
- `pipeline` 默认关闭。打开后按标点、换行和角色标签拆分，每两句一组，使用同一个常驻实例连续请求，上一组仍在播放时即可生成下一组。配合 `stream_playback` 或 `on_pcm` 使用，最终仍返回合并的 Voice。各组独立推理，每组单独应用 max_frames 和种子，可能改变音色、情绪衔接或停顿。需要保持完整上下文时关闭分句。
- 设置真实模型测试所需的环境变量和 `SSUI_DRAMA3_PIPELINE=1`，运行 `yarn test --test model.drama3_model_test.Drama3ModelTest.test_pipeline` 可对比预热后分句、整段及再次分句的首包和总耗时。

### 增量文本输入与动态专家缓存

在 Python 里，`GenDrama3` 可以直接接收文本片段迭代器。角色标签可以跨片段；中文句末标点、换行和新角色会触发提交。上游结束时提交剩余文本。适合已有 LLM 流或队列。以下示例中第一句的 PCM 会在请求第二句文本前返回。

```python
from ssui import SSUIConfig
from ssui_voice.Drama3 import GenDrama3

config = SSUIConfig()("Drama 3")
config["placement"] = "hybrid"
config["cpu_expert_layers"] = 16
config["expert_cache_mib"] = 0
chunks = iter(["<|spe", "aker:0|> 你听见了吗？", "<|speaker:1|> 听见了，", "是雨声。"])
voice = GenDrama3(config, chunks, on_pcm=lambda pcm, rate: print(len(pcm), rate))
```

迭代器由调用线程按需读取，每句话使用一次独立的常驻服务请求。各句之间没有共享文本注意力状态。若上游需要并行生成，可由上游线程向队列写入片段，向 GenDrama3 传入 `iter(queue.get, None)` 并在上游结束时写入 None。工作流的普通字符串输入方式不变。

`expert_cache_mib` 是现有 llama.cpp 的 GPU 专家缓存预算，默认 0。仅用于 hybrid 且有 CPU 专家、cpu_moe_32 或 cpu_moe_all。需要支持 `--moe-cache-mib` 的版本，缓存会额外占用显存，启用后需实测传输开销。它与复用成品 WAV 的 reuse_audio 相互独立。

### 实验性 Q3_EXPERT

使用现有 llama-quantize 将 ggml-org Q4_K_M 的路由专家重新量化为 Q3_K。以下命令以 b13791 和当前 Q4_K_M 为准。请使用新的输出路径，避免覆盖原文件。二次量化有损，保留原始权重用于质量对照。

```sh
llama-quantize --allow-requantize --tensor-type 'ffn_.*_exps.weight=q3_k' --tensor-type 'attn_.*.weight=q8_0' --tensor-type 'ffn_.*_shexp.weight=q8_0' --tensor-type 'ssm_(alpha|beta|out).weight=q8_0' --output-tensor-type q8_0 drama-3-Q4_K_M.gguf drama-3-Q3_EXPERT.gguf Q4_K_M 8
```

将输出和原配套 mmproj-drama-3-BF16.gguf 放在仓库 models/drama3/ 或 SSUI_DRAMA3_DIR 下。也可通过 SSUI_DRAMA3_Q3_FILE 单独指定主文件。选择 Q3_EXPERT 和手动 placement，显存足够时可使用 hybrid、cpu_expert_layers=0。auto 的显存估计仍仅适用于 Q4_K_M。

真实测试可设置 SSUI_DRAMA3_VARIANT、SSUI_DRAMA3_CACHE_MIB 运行 test_consecutive。另设 SSUI_DRAMA3_INCREMENTAL=1 后运行 `yarn test --test model.drama3_model_test.Drama3ModelTest.test_incremental` 检查增量回调顺序。

### 实验性 Q3_COMPACT

紧凑版仍将专家压到 Q3_K，并允许 Q4_K_M 配方重压其他权重，包括部分注意力、共享专家和输出层。使用相同的配套模型和目录，主文件名为 drama-3-Q3_COMPACT.gguf。此选项仅用于本地文件，不会从线上查找同名权重。

```sh
llama-quantize --allow-requantize --tensor-type 'ffn_.*_exps.weight=q3_k' drama-3-Q4_K_M.gguf drama-3-Q3_COMPACT.gguf Q4_K_M 8
```

本机两版 Q3 均从原 Q4 重新量化，未验证语音质量等价。转换时始终写入新文件，不要原地修改共享缓存或硬链接。Q3_EXPERT 适合优先保留非专家精度，Q3_COMPACT 适合优先降低显存。

### 语音专用输出层（实验性）

`speech_head=torch` 保留 Q4_K_M Vulkan 主模型、主码 GPU 采样与原声码器。独立的 PyTorch/ROCm 进程从原始 BF16 mmproj 加载 13 层声学塔，批量处理提示词。每档 KV 长度（512、2048）各有两张图。前 5 层算出第一个辅助码后，主模型即可使用下一帧嵌入，与后 8 层重叠执行。两个进程共享主存，管道仅传递命令、就绪信号和错误。后续音频块解码可与下一帧计算重叠。

首次运行会在语音包目录生成约 458 MiB 的 `dac-v1-*.gguf` 私有解码缓存，按原文件大小和修改时间区分版本。目录需要可写。该缓存只供固定版本的声码器使用，不可代替原始 mmproj。设置 `SSUI_DRAMA3_SERIAL_TOWER=1` 并重启常驻进程，可在相同缓存、共享内存和声码器调度下对照串行执行。与 gpu 模式相比，采样与数值精度差异可能改变同种子音频。

Windows 专用推理进程在主模型上传期间分阶段收缩工作集，完成加载后停止收缩。文件映射仍然有效，系统可保留文件缓存。ROCm 声学塔逐张量映射并上传矩阵权重。每帧已知索引的 14 行 BF16 嵌入在主存查表后一次上传，依赖图内采样的表仍驻留显存。R9700 32 GiB 上五段连续对白结束前，两进程工作集合计约 1.16 GiB，专用显存约 23.05 GiB。工作集会随访问的嵌入行数变化，不代表系统全部内存占用。

使用下文相同的 Q4 语音包和环境变量，设置 `SSUI_DRAMA3_HEAD=torch`，执行 `yarn test --test model.drama3_model_test.Drama3ModelTest.test_tower_replay` 校验图与逐算子结果。端到端对照用 test_consecutive，设置 `SSUI_DRAMA3_BENCH=resident`、`SSUI_DRAMA3_STREAM=1`，分别选择 gpu 和 torch，并为两轮指定不同的 SSUI_MODEL_OUTPUT_DIR。

常驻推理进程在固定种子的请求结束后，利用空闲时间在新的声学塔状态中预处理系统提示词。新连接到来时在行边界停止。下次请求会检查种子并逐字节核对主模型实际输出的隐藏向量，失配时重新计算。主模型保持原有 64 行分块，长提示词上一块的声学塔可与下一块主模型并行。逐帧的九个剩余码仍由运行时一次调用生成，后续帧依赖其嵌入。采样借用主存中的 logits 视图，仅在下一次解码前有效，Vulkan 到 OpenCL 仍需经主存。

基准测试可给 test_consecutive 设置 `SSUI_DRAMA3_GAP_MS=200` 模拟两次请求间的空闲时间，默认不等待。给 test_graph_profile 设置 `SSUI_DRAMA3_IDLE=1` 会在相邻请求间单独记录预处理时间。比较总吞吐时需计入这部分工作，不能只看预处理好的请求耗时。

使用现有 Windows x64 llama.cpp **b13791 / fb89eb95f** 安装包中的 DLL 和 SSUI Python 环境。绑定与该版本的 ABI 对应，其他版本请使用默认 `speech_head=standard`。仅支持本地 Drama 3 Q4_K_M、文本输入、`placement=hybrid`、`cpu_expert_layers=0`。此模式会常驻，显存需求接近全 GPU Q4，运行前请留出足够空间。

1. 将原始 `drama-3-Q4_K_M.gguf` 和 `mmproj-drama-3-BF16.gguf` 放到仓库 `models/drama3`，也可用 SSUI_DRAMA3_DIR 指向原始文件夹。保留原文件，推理时仍用它分词和查输入嵌入。
2. 在仓库根目录执行 `yarn drama3:pack models/drama3/drama-3-Q4_K_M.gguf models/drama3/q4-speech`。如果使用其他原始目录，要相应替换第一个路径。生成独立 speech.gguf 和 speech.json，额外占约 18.4 GiB。可用 SSUI_DRAMA3_PACK 覆盖输出文件的查找目录。不要覆盖已有文件。原始模型发生变化时在新目录重新生成。
3. 在工作流选择 `speech_head=cpu` 或 `gpu`。两种都由 Vulkan 计算主模型和声学塔。cpu 在 Python/NumPy 采样主语义码。gpu 优先在常驻推理进程内用 AMD OpenCL 单次调度完成排序、核采样和重复码重抽，分数仍经主存传递。OpenCL 初始化或试运行失败时退回独立的 ROCm/CUDA PyTorch 采样进程。两种模式均将声码器与下一步主模型解码并行，声学塔和声码器仍串行访问共享状态。
4. 主模型从完整词表中保留 EOS 和 4096 个语义码的输出行。语义码 0 按原有采样规则排除。与 standard 的随机数实现不同，同种子不保证产生同一句录音。使用普通 Voice、增量输入、分句、预热、流式播放的方式不变。

主模型的单帧解码使用独立的固定形状输入缓冲区和批次，由运行时复用 GGML 主模型计算图。提示词预填充与单帧解码切换时可能重建图。声学塔、采样和声码器仍分别调度。设置下述验证环境变量后，用 `SSUI_DRAMA3_PROFILE=local` 和 `yarn test --test model.drama3_model_test.Drama3ModelTest.test_graph_profile` 测试同进程采样，设为 `gpu` 对照旧独立进程，设为 `cpu` 对照 NumPy。仅在对照实验中设 `LLAMA_GRAPH_REUSE_DISABLE=1` 关闭主模型图复用。PROFILE 第 0 组为预热，graphs 是该次主模型图复用次数，首包时间不含模型加载。test_graph_sampler 在 local 下直接验证 OpenCL 采样。

验证时设置 SSUI_RUN_MODEL_TESTS=1、SSUI_LLAMA_TTS、SSUI_DRAMA3_DIR、SSUI_DRAMA3_PACK。对照测试 `yarn test --test model.drama3_model_test.Drama3ModelTest.test_projection` 先设 SSUI_FULL_HEAD=1 记录原始候选分数，再设 0 复测。test_speech_loop 对比串行和异步解码，test_graph_sampler 验证采样图。test_consecutive 使用 SSUI_DRAMA3_HEAD=cpu、gpu 或 standard 对照，需设 SSUI_DRAMA3_PLACEMENT=hybrid、SSUI_DRAMA3_CPU_LAYERS=0。测试中间产物与权重均不随代码分发。
