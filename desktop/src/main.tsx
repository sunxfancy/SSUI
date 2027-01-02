import React, { Component } from "react";
import ReactDOM from "react-dom/client";
import App from "./App";
import Install from "./Install";
import tray_init from "./tray.js";
import { BlueprintProvider } from "@blueprintjs/core";
import GlobalStateManager, { browserMock, mockMode } from "./services/GlobalState";
import ExecutorService from "./services/Executor";
import ServerService from "./services/Server";
import { connectAgent } from 'ssui_components';
import { desktopAgentCommands } from './services/AgentCommands';
import { resolvePortConflicts } from "./services/PortService";
import { enableMapSet } from 'immer'

// 载入 i18n
import './i18n/i18n.js';

// 载入样式
import "normalize.css";
import "@blueprintjs/core/lib/css/blueprint.css";
import "@blueprintjs/icons/lib/css/blueprint-icons.css";
import "./App.css";

interface RootState {
  root?: { path: string, version: string, host: string, port: number };
  isLoading: boolean;
}


class Root extends Component<{}, RootState> {
  private stopAgent?: () => void;
  private isInitialized: boolean = false;

  constructor(props: {}) {
    super(props);
    this.state = {
      root: undefined,
      isLoading: true
    };
  }

  async initRoot() {
    // 如果已经初始化过，则直接返回
    if (this.isInitialized) return;

    try {
      // 标记为已初始化
      this.isInitialized = true;

      // 初始化全局状态
      await GlobalStateManager.getInstance().initialize();
      // 从全局状态获取 root 信息
      const rootState = GlobalStateManager.getInstance().getRootState();
      enableMapSet()
      // 先画出默认页面，服务器启动和端口等待都不要挡住界面
      this.setState({ root: rootState || undefined, isLoading: false });

      if (rootState?.path) {
        console.log('root path:', rootState.path);
        console.log('root version:', rootState.version);
        if (!browserMock) tray_init();
        if (mockMode) {
          document.title = "SSUI · Mock";
          return;
        }

        // 自动启动服务：先检查端口是否被外部进程占用
        try {
          const useExternalServer = await resolvePortConflicts();

          if (useExternalServer) {
            console.log('使用现有外部服务器，跳过自动启动');
          } else {
            // 启动服务器服务
            const serverResult = await ServerService.getInstance().startServer();
            console.log('服务器服务启动结果:', serverResult.message);

            // 启动执行器服务
            const executorResult = await ExecutorService.getInstance().startExecutor();
            console.log('执行器服务启动结果:', executorResult.message);
          }
        } catch (error) {
          console.error('启动服务时出错:', error);
        }
      }
    } catch (error) {
      console.error('初始化失败:', error);
    } finally {
      this.setState({ isLoading: false });
    }
  }

  componentDidMount() {
    // Separate relay also exposes installer controls before the model server exists.
    this.stopAgent = connectAgent('SSUI Native / Installer', desktopAgentCommands(), 'http://127.0.0.1:7424');
    this.initRoot();
  }

  componentWillUnmount() { this.stopAgent?.(); }

  render() {
    const { root, isLoading } = this.state;

    if (isLoading) {
      return <div>加载中...</div>;
    }

    return (
      <div data-testid="desktop-root" data-app-state={root?.path ? "ready" : "install"} style={{ height: "100%" }}>
        <BlueprintProvider>
          {root?.path ? <App /> : <Install />}
        </BlueprintProvider>
      </div>
    );
  }
}

ReactDOM.createRoot(document.getElementById("root") as HTMLElement).render(
  <React.StrictMode>
    <Root />
  </React.StrictMode>
);
