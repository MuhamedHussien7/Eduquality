import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  server: {
    host: true,
    port: 5173,
    // Windows + Docker does not report file changes, so check the files every 0.5s instead
    watch: { usePolling: true, interval: 500 },
  },
});
