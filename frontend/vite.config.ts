import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";
import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import type { Plugin } from "vite";
import { defineConfig } from "vitest/config";

const AGENT = process.env.INTERNOS_API ?? "http://127.0.0.1:8765";

/** Puts Swagger UI next to the pages, so the API documentation needs no server on the internet. */
function localApiDocs(): Plugin {
  const require = createRequire(import.meta.url);
  return {
    name: "local-api-docs",
    apply: "build",
    generateBundle() {
      for (const name of ["swagger-ui-bundle.js", "swagger-ui.css"]) {
        const source = readFileSync(require.resolve(`swagger-ui-dist/${name}`));
        this.emitFile({ type: "asset", fileName: `api-docs/${name}`, source });
      }
    },
  };
}

export default defineConfig({
  plugins: [react(), tailwindcss(), localApiDocs()],
  resolve: { alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) } },
  build: {
    outDir: "../src/internship_agent/dashboard/static",
    emptyOutDir: true,
    // Files inside the page would need a weaker content security policy.
    assetsInlineLimit: 0,
    // The files come from this computer, so a smaller first download gains nothing.
    chunkSizeWarningLimit: 700,
  },
  server: {
    host: "127.0.0.1",
    port: 5173,
    strictPort: true,
    // The browser talks to one address only, so the API never has to allow another origin.
    proxy: { "/api": { target: AGENT, changeOrigin: true } },
  },
  test: {
    environment: "jsdom",
    include: ["src/**/*.test.{ts,tsx}"],
    setupFiles: ["src/test/setup.ts"],
    restoreMocks: true,
    testTimeout: 20_000,
  },
});
