import { defineConfig } from "vite";
import vue from "@vitejs/plugin-vue";
export default defineConfig({
  plugins: [vue()],
  server: { proxy: { "/api": "http://127.0.0.1:8080" } },
  base: "./",
  // OL is native ESM. Keep its deep imports in one module graph so lazy route
  // discovery/re-optimization cannot introduce duplicate class constructors.
  optimizeDeps: { exclude: ["ol"] },
});
