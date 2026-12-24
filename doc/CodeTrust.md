# 脚本和插件的本机信任策略

SSUI Server 与 Executor 只适合由同一可信用户控制的本机环境。**列出脚本函数、准备参数时就可能运行 Python**。授权表示你接受整个项目中的同目录模块、模型、依赖、后续更改和原生库以当前账户权限读写文件、联网和启动程序。RestrictedPython 只限制部分语法和导入，不能隔离插件或 Python 依赖。需要隔离时请在无凭据的独立虚拟机中运行，用操作系统限制文件挂载及出站网络。

## 授权与撤销

1. 外部工作流先导入独立目录。检查脚本、同目录模块、Flow、依赖、插件和模型来源。导入、校验和、项目中的 YAML 与参数均不能授予权限。
2. 审查通过后，在启动 SSUI 的终端中设置绝对路径。PowerShell 示例

   ```powershell
   $env:SSUI_TRUSTED_PROJECTS = 'D:\Work\reviewed-project;D:\Work\another-reviewed-project'
   $env:SSUI_TRUSTED_EXTENSIONS = 'D:\SSUI\extensions\MyPlugin'
   ```

   在 Linux 和 macOS 使用 `export` 和冒号分隔多个路径。项目授权递归包含子目录，插件授权只匹配具体插件目录。不要授权用户主目录、下载目录或共享可写目录。插件仍需安装在 SSUI 的 extensions 目录中。禁止使用相对路径或磁盘根目录。
3. 让 Server 和 Executor 从相同环境重新启动。桌面端新建或复制到外部目录的工作流同样需要项目授权。修改代码后重新审查。撤销时删除对应变量条目并完全重启两个进程，清除已加载的 Python 模块。

安装树中的 examples、desktop/src-tauri/workflow 及 backend/code_trust.py 中列出的内置插件路径属于应用安装信任范围。保护安装目录免受未授权写入，这里没有签名校验。未知插件被跳过并在启动日志提示。未授权项目在脚本发现、准备、执行与 Flow 编译时返回错误。Executor 独立检查任务路径，拒绝关闭 RestrictedPython 的任务。UI 的 function 参数只接受 ss_executor/__main__.py 中 PARAM_FACTORIES 列出的完整工厂名。添加新工厂时需审查其参数和行为，并更新测试。

## 文件和网络

脚本与文件路由要求本机客户端、本机 Host 和本机浏览器来源（含 Tauri）。媒体上传只接受支持的单文件名并写入项目 input 目录，重名保留原文件。文本保存接口拒绝改写安装树的 extensions，修改已授权项目时需提交现有文件的 expected_version。版本号只用于并发控制，不能认证用户。代码编辑器支持版本化保存。新建受信任文件请使用本地编辑器。

本机客户端可通过文件接口访问账户可读文件，编辑项目，并调用获准的 SDK 工厂。不要向不受信任的本机进程、网页、代理或局域网开放 API、调度器和 WebSocket。上述检查不提供服务级身份认证，也不覆盖直接在 Python 中调用 SSLoader 或手动导入模块的开发者代码。执行可信任务后，系统不会按每次文件访问或联网操作再次询问。
