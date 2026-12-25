/**
 * The serverless mode has to give the same answers as the API.
 * Run: node test/static-api.test.mjs
 */
import assert from "node:assert/strict";
import { companyTimeline, createStaticApi, refreshHealth } from "../src/staticApi.js";

let passed = 0;
async function check(name, fn) {
  await fn();
  passed += 1;
  console.log(`PASS: ${name}`);
}

const NOW = Date.parse("2026-12-20T12:00:00Z");
const source = (lastSuccess, extra = {}) => ({
  source: "greenhouse", status: "healthy", last_success_at: lastSuccess,
  consecutive_failures: 0, ...extra,
});

await check("old files cannot keep claiming that everything is healthy", () => {
  const at = (iso, extra) =>
    refreshHealth({ overall: "healthy", sources: [source(iso, extra)] }, NOW).overall;
  assert.equal(at("2026-12-20T06:00:00"), "healthy");
  assert.equal(at("2026-12-19T06:00:00"), "degraded");
  assert.equal(at("2026-12-10T06:00:00"), "dead");
  assert.equal(at("2026-12-20T06:00:00", { consecutive_failures: 1 }), "degraded");
});

await check("a source that never succeeded stays dead", () => {
  const health = { overall: "dead", sources: [source(null, { status: "dead" })] };
  assert.equal(refreshHealth(health, NOW).overall, "dead");
});

await check("timeline is rebuilt with dates across a month boundary", () => {
  const file = { start: "2026-11-30", days: 1, counts: { Acme: [3, 2] } };
  assert.deepEqual(companyTimeline(file, "Acme").series, [
    { date: "2026-11-30", open_postings: 3 },
    { date: "2026-12-01", open_postings: 2 },
  ]);
  assert.equal(companyTimeline(file, "Nobody"), null);
});

await check("a file is downloaded once, but a failure is retried", async () => {
  let calls = 0;
  let ok = false;
  const api = createStaticApi("./data", async () => {
    calls += 1;
    return { ok, status: 503, json: async () => ({ total: 5 }) };
  });
  await assert.rejects(api.fetchMeta(), /503/);
  ok = true;
  assert.equal((await api.fetchMeta()).total, 5);
  await api.fetchMeta();
  assert.equal(calls, 2);
});

console.log(`\n${passed} check(s) passed`);
