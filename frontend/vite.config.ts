import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [react()],
  // 개발할 때만 쓴다. /health 요청을 내 컴퓨터의 백엔드로 보낸다.
  server: { proxy: { "/health": "http://127.0.0.1:8000" } },
});
