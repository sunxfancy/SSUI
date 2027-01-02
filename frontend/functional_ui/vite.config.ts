import { defineConfig, searchForWorkspaceRoot } from "vite";
import react from "@vitejs/plugin-react";
import path from 'path'
import fs from 'node:fs'
import customImport from './customImport'

const backend = process.env.VITE_SSUI_MOCK === '1' ? '127.0.0.1:7422' : 'localhost:7422';
const host = process.env.TAURI_DEV_HOST;

// https://vitejs.dev/config/
export default defineConfig(async ({ mode }) => {
  return {
    base: "/functional_ui/",
    plugins: [
        react(),
        customImport()
    ],

    // Vite options tailored for Tauri development and only applied in `tauri dev` or `tauri build`
    //
    // 1. prevent vite from obscuring rust errors
    clearScreen: false,
    // 2. tauri expects a fixed port, fail if that port is not available
    resolve: {
      alias: [
        {
          find: /^ssui_components\/dist\/style\.css$/,
          replacement: path.resolve(__dirname, '../ssui_components/dist/style.css'),
        },
        {
          find: /^ssui_components$/,
          replacement: path.resolve(__dirname, '../ssui_components/src/index.ts'),
        },
      ],
    },
    server: {
      // Worktrees may share node_modules via a junction. Serve dependency fonts
      // and other CSS assets from that resolved directory as well.
      fs: { allow: [searchForWorkspaceRoot(__dirname), fs.realpathSync(path.resolve(__dirname, '../../node_modules'))] },
      port: 7420,
      strictPort: true,
      host: host || false,
      hmr: host
          ? {
            protocol: "ws",
            host,
            port: 7421,
          }
          : undefined,
      watch: {
        // 3. tell vite to ignore watching `src-tauri`
        ignored: ["**/src-tauri/**"],
      },
      proxy: {
        '/api': {
          target: `http://${backend}`,
          changeOrigin: true,
          ws: true,
        },
        '/config': {
          target: `http://${backend}`,
          changeOrigin: true,
        },
        '/file': {
          target: `http://${backend}`,
          changeOrigin: true,
        },
        '/extension': {
          target: `http://${backend}`,
          changeOrigin: true,
        },
        "/ws": {
          target: `ws://${backend}`,
          changeOrigin: true,
          ws: true,
        }
      }
    },
  }
});
