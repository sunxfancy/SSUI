Stable Scripts UI
====================

![CI](https://github.com/sunxfancy/SSUI/actions/workflows/ci.yml/badge.svg) [English Readme](Readme.md)

Stable Scripts UI 是一个基于网页的用户界面，用于 `Stable Scripts` - 一种可以被其他用户轻松复现相同结果的 Python 脚本，用于运行生成式AI模型。

Linux 安装、CUDA 环境与实测范围见 [Linux 安装与验收](doc/Linux.md)。
开发者可从[模块导航](doc/Modules.md)进入各目录说明，并参考[构建指南](doc/BuildSystem.md)与[测试指南](doc/Testing.md)。


![Desktop Version](doc/images/presentation.png)


## 为什么选择 Stable Scripts？

与其他稳定扩散/生成式AI界面相比，SSUI 有 5 个主要优势：

- **易于使用**：快速创建、运行和分享稳定脚本，这些脚本是自包含的，可以自动下载必要的 Python 模块、AI 模型和其他依赖数据。
- **可复现**：脚本、依赖的模块和 SSUI 本身都是标记版本的。脚本可以在与脚本作者完全相同的环境中运行。
- **管理功能**：在一个集中的地方管理您的模型和配置。
- **强类型**：所有资源（包括模型）都是强类型的，可以防止被误用。
- **可定制**：您可以自定义脚本、类型、模型、面板、加载器、UI框架等。

### 项目管理

目前，大多数生成式AI工具都是基于节点的，这对于大规模工作流程来说并不友好。SSUI提供了一个项目管理系统，其中包含运行脚本所需的所有必要信息。

使用SSUI，您可以复制项目并与朋友分享。他们可以轻松地使用所有必要的资源重现结果。

![项目管理](doc/images/SSUI-project.gif)

### 模型管理

SSUI提供了一个模型管理系统，可以帮助您轻松地从Civitai、HuggingFace和本地文件下载和安装模型。

![模型管理](doc/images/SSUI-model-adding.gif)

### 更好的集成

Stable Scripts提供了良好的集成能力，可以让您在不同场景中使用。一旦编写了脚本，它可以通过以下方式调用：
1. 其他脚本
2. 在功能性UI中
3. 在画布中 - 如果函数的输入和输出包含图像
4. 在其他扩展中

![集成](doc/images/SSUI-callable-use-case.gif)

### 开发者工具

从[图像、视频与 3D 示例](examples/reference/README.md)开始，上传一张图片即可在 CPU 上体验自动 UI。分享单脚本工作流前，请阅读[导入导出说明](doc/WorkflowBundle.md)和[本机信任配置](doc/CodeTrust.md)。

开发插件可从 [HelloSSUI](samples/plugins/HelloSSUI) 入手，参考[插件 API 与版本兼容规则](doc/PluginAPI.md)。

我们提供了VSCode插件来帮助您编写Stable Scripts。您可以在VSCode内编辑代码并运行脚本。

![VSCode插件](doc/images/vscode-plugin.png)

## 如何编写Stable Scripts？

详细请参考[Stable Scripts](doc/StableScripts.md)文档。

目前支持的模型有：
- SD1
- SDXL
- Flux
- FLUX.2 Klein（文生图、单图及多参考图编辑）

一个Stable Script必须包含3个部分：

### 1. 引入必要的模块
```python
from ssui import workflow, Prompt, Image, Noise
from ssui_image.SD1 import SD1Model, SD1Clip, SD1Latent, SD1Lora, SD1Denoise, SD1LatentDecode, SD1IPAdapter
from ssui.config import SSUIConfig
from typing import List, Tuple
```

### 2. 定义配置对象
```python
config = SSUIConfig()
```

### 3. 定义工作流函数，包含所有必要的类型提示。这些类型提示将用于生成UI。
```python
@workflow
def txt2img(model: SD1Model, positive: Prompt, negative: Prompt) -> Image:
    positive, negative = SD1Clip(config("Prompt To Condition"), model, positive, negative)
    latent = SD1Latent(config("Create Empty Latent"))
    latent = SD1Denoise(config("Denoise"), model, latent, positive, negative)
    return SD1LatentDecode(config("Latent to Image"), latent)
```

配置对象将定义工作流中的每个步骤，您必须将其作为每个API调用的第一个参数传递：

```python
latent = SD1Latent(config("Create Empty Latent"))
```
如果有可配置的参数，这些控件将在UI的详细面板中生成。

![可配置参数](doc/images/details-panel.png)

## 设置开发环境

### 无 GPU 联调完整应用

在仓库根目录使用 Node.js 20+、Yarn Classic 和 Python 3.12。已有完整开发环境可直接运行最后一行。首次安装只需要以下依赖，跳过常规安装中的模型和推理环境。

```bash
SSUI_CI_SKIP_INSTALL=1 yarn install --frozen-lockfile
python -m venv .venv
node dependencies/venv.cjs python -m pip install -r dependencies/mock-requirements.txt
yarn dev:mock --web
```

PowerShell 中将第一行换成以下三行。已有 `.venv` 时跳过创建步骤。

```powershell
$env:SSUI_CI_SKIP_INSTALL = "1"
yarn install --frozen-lockfile
Remove-Item Env:SSUI_CI_SKIP_INSTALL
```

| 命令 | 用途 |
|---|---|
| `yarn dev:mock --web` | 在 [浏览器](http://localhost:1420/) 加载桌面应用的 React 界面和功能页。工作区固定为 `examples/basic`，模拟 Tauri 的目录读取，不支持托盘、原生文件对话框和文件树增删。 |
| `yarn dev:mock` | 启动 Tauri 桌面应用，使用真实工作区和文件管理。需先安装 [Tauri 系统依赖](https://v2.tauri.app/start/prerequisites/)。 |
| `yarn dev:mock:server` | 单独启动 [FastAPI Mock 服务](http://127.0.0.1:7422/docs)，可供其他客户端联调。 |
| `yarn test:mock` | 检查接口、脚本解析、工作流、任务和 WebSocket 事件。 |

前两种启动方式已包含 Mock 服务和功能页热更新服务（7420），请先关闭占用 1420、7420、7422 的开发实例。修改 `desktop/src`、`frontend/functional_ui/src`、`frontend/ssui_components/src` 可热更新。修改 Python 服务后重启命令。

1. 打开 `examples/basic`，点击 `workflow-sd1.py`，选择模拟模型并运行。任务队列会显示进度，结果区显示固定测试图片。打开高级参数中的 **Mock → fail** 可复现失败。
2. 点击 `example.flow` 查看节点和连线，切换到 Functional UI 测试编译和参数输入。模型、扩展、设置和队列共用同一服务。
3. [Mock 实现](server/mock_server.py) 复用 FastAPI 路由、工作流编译器和任务服务。它通过 AST 读取 `@workflow` 类型注解，不运行用户脚本、扩展 Python 入口或模型。动态类型、真实推理参数和部分媒体输出需要正式环境验证。模型搜索与下载使用离线数据。打开「添加模型」的本地扫描功能，选择目录会返回虚拟路径 `mock://models`。可模拟安装标为 20 GB 的模型，只有元数据写入 Mock 配置，不扫描本地模型目录，不创建下载目录、权重文件或软链接。扩展静态界面需单独构建，例如 `yarn build:components && yarn build:canvas`。

**文件保存会写入磁盘**，包括浏览器模式下的示例脚本。建议在测试项目上操作。Mock 配置保存在 `resources/mock/ssui_config.json`，请勿填入真实令牌。服务仅用于可信本机环境。按 Ctrl+C 退出，恢复真实推理时使用完整依赖和 `yarn dev:desktop`。

### 依赖项

首先，请检查您的设备上是否安装了以下依赖项。

- nodejs 和 yarn
  - 请从以下地址下载：https://nodejs.org/en/download
  - npm install --global yarn

- rustc 和 cargo
  - 请查看 https://www.rust-lang.org/tools/install


### Nodejs 和 Python 环境

以下命令将为您安装 yarn 包和 '.venv' 中的嵌入式 Python 环境以及必要的 Python 包。

```bash
yarn
```


### 运行开发服务器

要快速开始开发，您可以将桌面项目作为入口点运行：
```bash
yarn dev:desktop
```

或者为功能 UI 开发启动额外的热重载服务器：
```bash
yarn dev:desktop
yarn dev:functional_ui
```

或者您可以手动启动服务器、执行器、功能 UI 和桌面，这样可以给您更多的灵活性和清晰的消息：

```bash
yarn dev:server
yarn dev:executor
yarn dev:functional_ui
yarn dev:desktop
```

- 应用服务器：http://localhost:7422/
- API 文档服务器：http://localhost:7422/docs
- 功能 UI 开发服务器：http://localhost:7420/

### 不使用桌面项目运行示例

如果您正在开发功能 UI，您可以直接从网页浏览器运行它：

```bash
yarn dev:server
yarn dev:executor
yarn dev:functional_ui
```

示例 URL：
```
http://localhost:7420/?path=<example_path>/basic/workflow-sd1.py
```

### 下载测试模型

要测试图像生成，您需要以下模型，包括：

- SD1.5
- SDXL
- Flux

您可以从以下地址下载：
https://huggingface.co/datasets/sunxfancy/TestModels/tree/main 


### 使用 Git Hooks 检查代码

我们推荐使用 [pre-commit](https://git-scm.com/book/ms/v2/Customizing-Git-Git-Hooks) 在提交前检查代码。

```bash
git config --local core.hooksPath .githooks/
```
