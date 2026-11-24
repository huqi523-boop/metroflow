import { existsSync, readFileSync } from "node:fs";
import { defineConfig, defineWorker } from "@cloudflare/config";

const runtime = new URL("./runtime.json", import.meta.url);
const origin = existsSync(runtime) ? JSON.parse(readFileSync(runtime, "utf8")).origin : "";

export default defineConfig({
  accountId: "e3f99ba0a8bb4d6b4bc2d2c80dc3c66a",
  worker: defineWorker({
    name: "metroflow-shanghai",
    compatibilityDate: "2026-11-23",
    entrypoint: "./proxy.mjs",
    workersDev: true,
    assets: { runWorkerFirst: ["/api/*"] },
    observability: { enabled: true, traces: { enabled: true } },
    env: {
      ORIGIN: { type: "text", value: origin },
      ASSETS: { type: "assets" },
    },
  }),
});
