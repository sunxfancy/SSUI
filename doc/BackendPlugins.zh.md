# 后端插件与依赖注入

[English](BackendPlugins.md)

`backend/application.py` 列出已迁移的图像、视频、语音、语言模型、三维和动作插件。其他节点继续使用扩展 API。应用先装配服务，调用时才导入具体模型实现。下面的示例需要本地 SD1 权重。

```python
from backend.application import create_application

with create_application(external=False) as app:
    print(app.states["image.SD1"])
    loader = app.capabilities["image.SD1"]
    model = loader.call("SD1Model.load", "models/sd1.safetensors")
```

## 工作流兼容性

SDK 导入、参数控件和工作流签名保留在 `extensions/*/ssui_*`。推理实现放在 `backend/plugins/<family>`，通过 `backend/contracts` 共享数据类型。插件通过注入的操作调用其他插件。例如，Qwen 像素图生成使用图像后处理服务，动作渲染使用 BVH 导出服务。

每个执行器拥有独立的应用。加载器在对应应用的作用域内执行工作流和转换参数。直接导入 SDK 时使用独立应用。模型工厂可以返回缓存的后端实例，SDK 无需复制权重即可识别其类型。脚本元数据保留原有的 SDK 模块名。

## 注册插件

可信的已安装 Python 包可通过 `ssui.backend_plugins` 入口组提供注册函数。这些函数在宿主进程中运行。工作流项目和扩展包仍受扩展清单和信任规则约束。

```python
from backend.plugins import Plugin

def register(registry):
    registry.register(Plugin(
        "example.device", ("example.device",),
        lambda devices: {"example.device": devices.select()},
        requires={"devices": "devices"},
    ))
```

入口加载或注册时抛出异常，系统会撤销该入口的部分注册。可通过 `app.states["entry:<name>"]` 查看原因。多个插件提供同一能力时，使用 `bindings={capability: provider_id}` 指定实现。可通过 `services` 注入调用方管理的依赖。关闭应用会释放应用自身持有的资源。

## 验证

```sh
yarn test --test backend_plugins_test
yarn test --test ss_executor_test
yarn test:dependency-config
node dependencies/venv.cjs python -m backend.plugins
node dependencies/venv.cjs python -m backend.plugins --check-imports
```

默认报告检查装配状态。导入检查还会加载具体实现，并可能报告缺少可选依赖。它不会使用真实权重生成结果。扩展自带的第三方源码和独立运行脚本保留原目录。依赖生成继续使用按 UTF-8 读写的 JavaScript 工具及 `dependencies/dependencies.yaml` 中的平台配置。
