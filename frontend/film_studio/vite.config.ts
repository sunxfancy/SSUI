import { defineConfig } from "vite";
export default defineConfig({
  build: { target: "es2022" },
  base: "/film_studio/",
  server: { proxy: { "/api": "http://localhost:7422" } },
});
