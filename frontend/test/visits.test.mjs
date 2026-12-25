// Run: node test/visits.test.mjs
import assert from "node:assert/strict";
import { arrivedSince, loadSaved, previousVisit, savedRows, storeSaved, toggleSaved } from "../src/visits.js";

const store = () => { const m = {}; return { getItem: (k) => m[k] ?? null, setItem: (k, v) => { m[k] = v; } }; };
const HOUR = 3_600_000;

const s = store();
assert.equal(previousVisit(100 * HOUR, s), null);
assert.equal(previousVisit(100.5 * HOUR, s), null);           // a reload is not a new visit
assert.equal(previousVisit(120 * HOUR, s), 100.5 * HOUR);
assert.equal(previousVisit(120.2 * HOUR, s), 100.5 * HOUR);   // and does not lose the old one
assert.equal(previousVisit(5, { getItem() { throw new Error(); }, setItem() { throw new Error(); } }), null);
console.log("PASS: remembers the previous visit across reloads");

const job = { id: 7, company: "Acme", title: "Engineer", city: "Oslo", region: null, country: "NO", kind: "hiring", role: "software", skills: [] };
let saved = toggleSaved([], job, "https://acme.example/7", 1);
storeSaved(saved, s);
assert.deepEqual(loadSaved(s), saved);
assert.equal(savedRows(saved, [job])[0].event, job);
assert.equal(savedRows(saved, [])[0].event, null);
assert.equal(savedRows(saved, [])[0].job.title, "Engineer");
assert.deepEqual(toggleSaved(saved, job), []);
s.setItem("pulsemap.saved", '{"bad":1}');
assert.deepEqual(loadSaved(s), []);
console.log("PASS: a saved job stays readable after the ad is gone");

assert.deepEqual(arrivedSince([{ id: 1 }], [{ id: 1 }, { id: 2 }]).map((e) => e.id), [2]);
assert.deepEqual(arrivedSince([], [{ id: 1 }]), []);
console.log("PASS: only jobs that were not there before arrive");
