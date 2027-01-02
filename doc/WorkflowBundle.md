# 单脚本工作流交换

在两台已安装 SSUI 的设备上使用同一版本的扩展。在仓库根目录运行以下命令。
导出端先准备 parameters.json，例如 `{"seed": 42, "prompt": "橙子"}`。
按脚本实际依赖重复传入 --package，使用 Python 发行包名。没有模型时省略两个模型选项。
有权重时，models.json 示例为

```json
{"org/model": {"version": "v1", "path": "demo/weights.safetensors"}}
```

```sh
node dependencies/venv.cjs python -m server.workflow_bundle export my_script.py share.json --parameters parameters.json --package Pillow --models models.json --model-root ./models
```

将 share.json 带到目标设备，单独准备输入素材、扩展、模型和依赖。
共享前请检查脚本和参数里是否含有密钥、个人数据或本机绝对路径。

```sh
node dependencies/venv.cjs python -m server.workflow_bundle check share.json --model-root ./models
node dependencies/venv.cjs python -m server.workflow_bundle import share.json restored --model-root ./models --trust-script
```

先审阅脚本和参数，确认来源可信后才传入 --trust-script。检查和导入均不会安装依赖、运行脚本或授予服务器执行权限。运行 Python 可能读写文件并访问网络。摘要只能核对内容，无法认证作者。

导入会创建新目录，拒绝覆盖。生成的 ssproject.yaml 使用当前 SSUI 版本和空依赖表，实际依赖检查由工作流清单负责。打开 restored/workflow.py，按 restored/parameters.json 恢复输入并运行。记录两端输出、设备和驱动差异。相同种子仍可能因硬件、算子或精度产生不同输出。

## 在本机服务重放

导出时用 --callable 指定入口函数（默认 generate），用 --details 指定含有 /api/execute 请求体中 details 对象的 JSON 文件（默认空对象）。--parameters 对应请求体的 params 对象。导入后，入口和 details 保存在 execution.json。

检查项目中的 Python 代码、参数中的函数描述符和依赖。确认可信后，将导入目录的绝对路径加入 Server 和 Executor 的 SSUI_TRUSTED_PROJECTS 并重启服务。运行前确认输入路径在新设备可用。run 使用当前目录文件，不会重新核对原包的摘要。

```sh
node dependencies/venv.cjs python -m server.workflow_bundle run restored --trust-script --port 7422
```

该命令直连 127.0.0.1（默认端口 7422），仅发送一次 POST /api/execute，不经过代理或跟随重定向。成功时标准输出为 JSON。连接失败、HTTP 错误和服务端报告执行失败时返回非零退出码。--trust-script 只确认本次操作，无法绕过服务端的信任检查。

## 格式与检查范围

ssui.workflow/1 内嵌 UTF-8 源码，以 script_sha256 标识源码版本。parameters 保存 JSON 参数，递归读取 /api/execute 的 params 和 details 中的整数 seed 及 seed.params.value，包括 items 内嵌套的函数描述符。唯一种子写入顶层 seed，无种子或存在多个不同种子时为 null，原始值分别保留在 parameters 和 details 中。packages 固定显式声明的已安装包版本，不自动推断动态导入或递归扫描依赖。models 按 ID 记录版本标签、根目录下的相对文件路径和 SHA256，分片权重应逐文件声明。environment 保存 SSUI 版本（源码环境使用 desktop/package.json，安装环境使用 ssui 发行包元数据）、Python 版本、系统和处理器架构。SSUI 版本、Python 主次版本、包版本、脚本或权重摘要不匹配会阻止导入。系统、架构和 Python 补丁版本差异仅警告。

运行 `yarn test_on workflow_bundle_test` 验证双目录迁移、损坏检测和 CLI 信任提示。该测试未覆盖异机推理。

## #152 双机验证记录

源端为 Windows AMD64、Python 3.12.8，目标端为 Windows ARM64、Python 3.12.15。两端使用 SSUI 0.3.0。测试脚本见 [portable.spec.ts](../tests/integration/portable.spec.ts)。

1. 源端自动 UI 调用 render，提交 seed 93，得到 `["sample-93"]`。从执行请求保存参数，导出单脚本包。
2. 首次额外声明 Pillow 12.2.0，目标端安装的是 13.0.0，依赖检查失败。此文本脚本没有使用 Pillow，因此在源端移除该声明并重新导出，脚本摘要和参数不变。依赖真实存在时应先准备匹配版本。
3. 目标端报告 Python 补丁版本与处理器架构差异，检查通过。导入独立目录后，使用真实 Executor 调用导入的函数、参数和 details，得到相同结果。

本次只验证确定性 CPU 文本工作流。目标端直接调用执行器。源端另有通过本机 HTTP 服务重放的集成测试。未验证跨设备 GPU 数值一致性、视频模型和外部素材迁移。
