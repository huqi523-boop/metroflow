import assert from "node:assert/strict";
import worker from "./proxy.mjs";

const requests = [];
const env = {
  ORIGIN: "https://test-metroflow.trycloudflare.com",
  ASSETS: {async fetch(request) { return new Response("static " + new URL(request.url).pathname); }},
};
globalThis.fetch = async (url, options) => {
  requests.push({url: String(url), options});
  return new Response(JSON.stringify({ok: true}), {
    headers: {"Content-Type": "application/json", "Set-Cookie": "metro_session=test; HttpOnly; SameSite=Strict"},
  });
};
const page = await worker.fetch(new Request("https://metroflow.test/"), env);
assert.equal(await page.text(), "static /");
assert.equal(requests.length, 0);
const query = await worker.fetch(new Request("https://metroflow.test/api/query?version=3"), env);
assert.equal(requests[0].url, env.ORIGIN + "/api/query?version=3");
assert.equal(requests[0].options.headers.get("X-Forwarded-Host"), "metroflow.test");
assert.match(query.headers.get("Set-Cookie"), /Secure/);
const login = await worker.fetch(new Request("https://metroflow.test/api/login", {
  method: "POST", headers: {Origin: "https://metroflow.test", "X-Metro-Request": "1"}, body: '{"password":"test"}',
}), env);
assert.equal(login.status, 200);
assert.equal(requests[1].options.method, "POST");
const blocked = await worker.fetch(new Request("https://metroflow.test/api/login", {
  method: "POST", headers: {Origin: "https://other.test"}, body: "{}",
}), env);
assert.equal(blocked.status, 403);
assert.equal((await blocked.json()).error, "Request origin verification failed");
assert.equal(requests.length, 2);
globalThis.fetch = async () => { throw new Error("Tunnel offline"); };
const offline = await worker.fetch(new Request("https://metroflow.test/api/catalog"), env);
assert.equal(offline.status, 503);
assert.match((await offline.json()).error, /offline/);
console.log("PASS static hosting, API forwarding, cookies, origin validation, and offline response.");
