# SSUI 插件 API 1.0

[独立示例 HelloSSUI](../samples/plugins/HelloSSUI) 只有清单和 Python 入口。示例复用 SSUI 的 FastAPI 环境，不需要模型、GPU 或额外安装依赖。

## 生成新插件

在 SSUI 根目录运行 `yarn build:extension_builder`，然后进入一个新建的空目录。使用 `node <SSUI根目录>/extension_builder/dist/index.js init` 生成带 Python 路由和前端模块的插件。目录名将作为插件名称。需要自选前后端时，在父目录运行同一命令并将 `init` 换为 `new`。

在生成的目录运行 `yarn install` 和 `yarn build` 构建前端，再运行 `node <SSUI根目录>/extension_builder/dist/index.js package` 生成归档。仅后端插件可跳过前端步骤。打包会执行插件自己的构建脚本，只对可信源码执行。安装时检查并解压归档，将含有 ssextension.yaml 的目录按下文授权。默认模板提供 `/extension/<名称>/hello` 和 `/extension/<名称>/ui/main.js`。

## 安装与运行

1. 先阅读 [信任策略](CodeTrust.md)，检查插件全部文件和依赖。插件以当前用户权限在宿主进程中执行，可以访问文件、网络并启动程序。只在可信本机使用。
2. 从仓库根目录启动 PowerShell。以下命令会先检查是否已安装同名目录，再复制示例、仅在当前终端授权该目录并启动 Server。若已有 Server，先正常关闭它。

   ```powershell
   $destination = Join-Path (Get-Location) 'extensions/HelloSSUI'
   if (Test-Path -LiteralPath $destination) { throw 'HelloSSUI already installed' }
   Copy-Item -LiteralPath 'samples/plugins/HelloSSUI' -Destination $destination -Recurse
   $env:SSUI_TRUSTED_EXTENSIONS = (@($env:SSUI_TRUSTED_EXTENSIONS, $destination) | Where-Object { $_ }) -join [IO.Path]::PathSeparator
   yarn dev:server:no_build
   ```

3. 在另一个终端检查加载状态并访问插件。

   ```powershell
   (Invoke-RestMethod 'http://127.0.0.1:7422/api/extensions').HelloSSUI
   Invoke-RestMethod 'http://127.0.0.1:7422/extension/HelloSSUI/hello?name=Alice'
   ```

   应看到插件版本 1.0.0、API 版本 1.0 和消息 `Hello, Alice!`。此例不需要 Executor。提供 Python SDK 时，Executor 也必须从相同信任环境启动。撤销授权后重启两个进程，再移出对应插件目录。

自动验证使用 `yarn test_on plugin_api_test`。测试复制同一示例至临时插件目录，通过真实 ExtensionManager 和 FastAPI TestClient 在进程内验证授权前的 404、授权后的插件目录与 HTTP 回应，并验证错误插件不会阻止其他插件注册。该测试不占用端口、不写入实际安装目录。

## 清单与兼容规则

每个插件安装为 extensions 下的独立子目录。入口清单必须是 UTF-8 编码的 `ssextension.yaml`。

| 字段 | 规则 |
| --- | --- |
| name | 唯一路由标识，以 ASCII 字母或数字开头，仅支持字母、数字、下划线和短横线。缺省使用目录名。 |
| version | 必填字符串，插件自己的发布版本，推荐语义化版本。 |
| api_version | 使用带引号的字符串 `"1.0"`。未声明的旧插件按 1.0 处理。当前宿主仅接受 1.0，拒绝数字 1.0、未知主版本和更高次版本，不自动降级。 |
| server.main | 默认 extension.py。入口可导出 `app = fastapi.APIRouter()`，路由自动加前缀 `/extension/{name}`。纯 SDK 可省略 app。空字符串禁用 Python 入口。 |
| server.packages | SDK 包名列表。建议使用唯一的 ssui_ 前缀包名。 |
| server.dependencies、server.venv | 描述 Python 依赖和环境。插件发现不会执行安装，使用前须独立审查并准备依赖。 |
| web_ui.dist、web_ui.mount | 默认 dist 和空挂载路径。静态资源位于插件路由前缀下，可追加以斜线分隔的字母、数字、短横线和下划线路径。将 dist 设为空字符串可禁用。 |

宿主和 Executor 均先检查授权、清单及入口路径。入口和静态目录必须位于插件目录内。新增可选字段应保持旧清单默认行为，改变既有字段语义或删除公开接口应升级主版本。新版 API 需要宿主明确支持才可加载。

服务按目录名排序。重名插件保留先注册的清单。清单错误、入口抛出普通异常或 SystemExit、app 类型错误均记录跳过原因，不注册失败插件的静态资源或文件打开器。用启动日志排查错误。失败时恢复 Python 搜索路径并撤销本次新增路由，但无法撤销模块导入产生的任意副作用，也不能防止进程崩溃、卡死或插件处理请求时抛错。

## 与扩展商城衔接

[#18 的扩展页面与商城](https://github.com/sunxfancy/SSUI/issues/18) 可用 `GET /api/extensions` 按 name 查询本机本次成功注册的插件，读取 version 和 api_version。市场元数据应单独保存可用版本、来源及兼容范围。不能从缺失条目推断未安装，也不应上传响应中的本地 path。安装、授权和启用需要分开处理。商城展示或下载不能授予代码执行权限。
