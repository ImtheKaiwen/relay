/// <reference types="vitest/config" />
import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// Loopback only: this preview is never exposed to the network.
export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: { host: "localhost", port: 1421, strictPort: true },
  preview: { host: "localhost", port: 1421, strictPort: true },
  build: { target: "es2022", sourcemap: false },
  test: { environment: "jsdom", globals: true, setupFiles: ["./src/test/setup.ts"], css: false },
});
