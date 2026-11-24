import { mkdir, copyFile } from "node:fs/promises";
import { resolve, join } from "node:path";
import { loadAndParseConfig } from "@cloudflare/config";
import { writeRootConfig, writeWorkerConfig, writeAssets, getWorkerBundleDir } from "@cloudflare/build-output-utils";

const root = resolve(import.meta.dirname);
const context = {isPreview: false, mode: "production"};
const parsed = await loadAndParseConfig(join(root, "cloudflare.config.ts"), context);
if (!parsed.result.success) throw parsed.result.error;
const {worker, accountId, complianceRegion} = parsed.result.data;
if (!worker.env.ORIGIN.value) throw new Error("Run start-sharing.ps1 before building the public site.");
const settings = {accountId, ...(complianceRegion ? {complianceRegion} : {})};
const bundle = getWorkerBundleDir(root);
await mkdir(bundle, {recursive: true});
await copyFile(join(root, "proxy.mjs"), join(bundle, "proxy.mjs"));
await writeRootConfig(root, settings, context);
await writeWorkerConfig({root, config: worker, manifest: {
  type: "complete", mainModule: "proxy.mjs", modules: {"proxy.mjs": {type: "esm"}},
}});
await writeAssets({root, sourceDirectory: resolve(root, "../static")});
console.log("Cloudflare build ready.");
