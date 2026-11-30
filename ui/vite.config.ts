import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// The built screen is written into the Python package, so the target machine needs no Node.
// While developing (`pnpm dev`), API calls go to a running `tally serve` on port 8765.
export default defineConfig({
  plugins: [react()],
  base: "./",
  build: {
    outDir: "../src/tally/web/static",
    emptyOutDir: true,
    sourcemap: false,
    assetsInlineLimit: 0,
  },
  server: {
    proxy: { "/api": "http://127.0.0.1:8765" },
  },
});
