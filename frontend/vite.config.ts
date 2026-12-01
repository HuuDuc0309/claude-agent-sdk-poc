import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Backend chạy ở :8000. Proxy cả HTTP và WebSocket để frontend chỉ gọi path tương đối.
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      "/api": {
        target: "http://127.0.0.1:8000",
        changeOrigin: true,
        ws: true,
      },
    },
  },
});