import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { runInNewContext } from "node:vm";

const html = readFileSync(new URL("../static/index.html", import.meta.url), "utf8");
const app = readFileSync(new URL("../static/app.js", import.meta.url), "utf8");
const releaseLogic = app.slice(app.indexOf("const processedPrefix"), app.indexOf("function chart"));
assert.match(html, /<html lang="en"/);
assert.match(html, /PostgreSQL/);
assert.doesNotMatch(html, /name=["']exclude["']/);
for (const tab of ["overview", "stations", "od", "network", "versions", "admin"]) {
  assert.ok(html.includes(`data-tab="${tab}"`), tab);
}

const start = "2017-06-17", end = "2017-08-31";
const raw = { id: 11, label: "Production", demo: 0, start, end };
const processed = { id: 10, label: "[processed] July release", demo: 0, start, end };
const older = { ...processed, id: 9, label: "[processed] Earlier release" };
const demo = { ...processed, id: 12, demo: 1 };
const fields = Object.fromEntries(["version", "station", "start", "end"].map(
  (name) => [name, { value: "", innerHTML: "" }]
));
let releases = [raw, demo, processed, older];
const ui = runInNewContext(releaseLogic + "\n({ refreshCatalog, isProcessed, releaseLabel, lineLabel })", {
  catalog: null,
  $: (id) => fields[id],
  api: async (path) => {
    assert.equal(path, "/api/catalog");
    return { versions: releases };
  },
  esc: (value) => value,
  stationOptions: () => "",
});

await ui.refreshCatalog();
assert.equal(Number(fields.version.value), processed.id);
assert.equal(fields.start.value, start);
assert.equal(fields.end.value, end);
assert.match(fields.version.innerHTML, /<option value="10">July release<\/option>/);
assert.equal(ui.releaseLabel(processed), "July release");
assert.equal(ui.isProcessed(demo), false);
assert.equal(ui.lineLabel(1, "1号线"), "Line 1");
fields.version.value = raw.id;
await ui.refreshCatalog();
assert.equal(Number(fields.version.value), raw.id);
await ui.refreshCatalog(older.id);
assert.equal(Number(fields.version.value), older.id);
releases = [raw, demo];
await ui.refreshCatalog();
assert.equal(Number(fields.version.value), raw.id);
console.log("PASS six English tabs, processed release priority, manual selection and fallback.");
