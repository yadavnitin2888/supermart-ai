import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  envDir: "..", // the single .env lives in the project root; only VITE_* reaches the browser
  server: { host: "127.0.0.1", port: 5183, strictPort: true },
  build: { chunkSizeWarningLimit: 900 },
});
