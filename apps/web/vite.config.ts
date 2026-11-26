/// <reference types="vitest/config" />
import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { createReadStream, existsSync, statSync } from "node:fs";
import type { IncomingMessage, ServerResponse } from "node:http";
import { resolve } from "node:path";
import { defineConfig, type Plugin } from "vite";

/*
 * The local vehicle model (rights not verified: never part of a build or a deployment). Only the
 * development and preview servers, bound to localhost, hand out the two fixed file names.
 */
function localVehicle(): Plugin {
  const directory = resolve(import.meta.dirname, "../../.local/vehicle");
  const files: Record<string, string> = { "/vehicle.json": "application/json", "/vehicle.glb": "model/gltf-binary" };
  const serve = (request: IncomingMessage, response: ServerResponse) => {
    const name = (request.url ?? "").split("?")[0] ?? "";
    const type = files[name];
    const path = resolve(directory, `.${name}`);
    if (!type || !existsSync(path)) {
      response.statusCode = 404;
      response.end();
      return;
    }
    response.setHeader("Content-Type", type);
    response.setHeader("Content-Length", String(statSync(path).size));
    response.setHeader("Cache-Control", "no-store");
    createReadStream(path).pipe(response);
  };
  return {
    name: "relay-local-vehicle",
    configureServer(server) {
      server.middlewares.use("/__vehicle", serve);
    },
    configurePreviewServer(server) {
      server.middlewares.use("/__vehicle", serve);
    },
  };
}

// Loopback only: this preview is never exposed to the network.
export default defineConfig({
  plugins: [react(), tailwindcss(), localVehicle()],
  server: { host: "localhost", port: 1421, strictPort: true },
  preview: { host: "localhost", port: 1421, strictPort: true },
  build: { target: "es2022", sourcemap: false },
  test: { environment: "jsdom", globals: true, setupFiles: ["./src/test/setup.ts"], css: false },
});
