import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

const engine = "http://127.0.0.1:47615";

export default defineConfig({
  root: "web",
  base: "./",
  plugins: [react()],
  build: { outDir: "dist", emptyOutDir: true, chunkSizeWarningLimit: 900 },
  // While working on the front end, `python -m poprocks` answers these
  server: { proxy: { "/api": engine, "/map": engine } },
});
