import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [react()],
  worker: { format: "es" },
  // The map library is most of the bundle and cannot usefully be split further.
  build: { chunkSizeWarningLimit: 1600 },
  server: { proxy: { "/api": process.env.API_URL ?? "http://127.0.0.1:8000" } },
});
