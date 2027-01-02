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

## P0 回归范围

[路线图 #152](https://github.com/sunxfancy/SSUI/issues/152) 沿用已合入的 [#153](https://github.com/sunxfancy/SSUI/pull/153) 真实服务基线。模型目录与下载由 [#154](https://github.com/sunxfancy/SSUI/pull/154) 提供，导入时只检查已准备的文件。[UI 状态保存 #32](https://github.com/sunxfancy/SSUI/issues/32) 和 [商城与 Canvas #18](https://github.com/sunxfancy/SSUI/issues/18) 单独跟踪。

- generation.spec.ts 通过页面按钮取消第二个请求。同步执行接口接受可选 X-SSUI-Task-Id 请求头，值为小写带连字符的 UUID v4。重复 ID 会被拒绝。任务分配给执行器后无法强制取消。
- portable.spec.ts 仅授权临时测试目录。检查未授权脚本在发现、准备、执行阶段均被拒绝。随后从自动 UI 获取实际执行参数，验证标量恢复、重复 ID 拒绝及 CLI 导出、检查、导入和本机 HTTP 重放。
- 参阅[工作流格式与双机验证](../../doc/WorkflowBundle.md)和[信任配置](../../doc/CodeTrust.md)。Windows 运行全量 Python 测试时可按 CI 设置 `$env:PYTHONUTF8="1"` 和 `$env:SSUI_BLENDER_HEADLESS_CPU_RENDER='1'` 后运行 `yarn test`。
