import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

const backend = process.env.TRAFFICFLOW_BACKEND ?? "http://127.0.0.1:8000";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    port: Number(process.env.TRAFFICFLOW_FRONTEND_PORT ?? 5173),
    strictPort: true,
    proxy: {
      "/api": backend,
      "/static": backend,
      "/ws": { target: backend.replace("http", "ws"), ws: true },
    },
  },
});
