# SSUI 真实服务集成测试

使用仓库的完整 Python 运行环境和 Yarn 依赖。测试通过 Server 加载构建产物，前端改动后需重新构建。在仓库根目录执行以下命令。

```sh
yarn build:components
yarn build:functional_ui
yarn playwright install chromium
yarn test:integration
```

Windows 已安装 Edge 时，可省略 Chromium 安装并在 PowerShell 设置 `$env:SSUI_TEST_BROWSER_CHANNEL='msedge'`。

Playwright 启动真实 Server 和 Executor，使用本机端口 17432 和 17433。运行前需保证两个端口空闲。测试项目、上传文件及结果位于 `tests/integration/test-results/`，下次运行会重建该目录。失败时可用 `yarn playwright show-trace <trace.zip 路径>` 查看请求和页面快照。

两个页面使用同一个 CPU 工作流。第一个页面先上传过窄的图片验证执行错误，再提交有效图片。工作流等待项目中的 hold 文件移除，让第二个页面提交的任务确定进入队列。测试调用真实取消接口，并检查 WebSocket 通知、页面提示和重试结果。最后核对输出文件数量、HTTP 内容及浏览器解码后的像素。此用例不覆盖运行中任务的强制中断、GPU 推理或 Tauri 安装包。
