import assert from "node:assert/strict";
import { changesSince, loadWatchlist, markSeen, renewed, saveWatchlist, toggleWatch } from "../src/watchlist.js";

const store = (value = null) => ({ value, getItem() { return this.value; }, setItem(_, v) { this.value = v; } });
const co = (company, hiring_count, layoff_count = 0) => ({ company, hiring_count, layoff_count });

let list = toggleWatch({}, co("Stripe", 10));
list = toggleWatch(list, co("Meta", 0, 2));
const s = store();
saveWatchlist(list, s);
assert.deepEqual(loadWatchlist(s), list);
console.log("PASS: survives a reload");

const later = [co("Stripe", 14), co("Meta", 0, 3)];
const rows = changesSince(list, later);
assert.deepEqual(rows.map((r) => [r.company, r.hiringDelta, r.layoffsDelta]), [["Meta", 0, 1], ["Stripe", 4, 0]]);
console.log("PASS: reports the change, new layoffs first");

assert.ok(changesSince(markSeen(list, later), later).every((r) => !r.hiringDelta && !r.layoffsDelta));
console.log("PASS: mark as seen resets the change");

assert.deepEqual(changesSince(list, []), []);
console.log("PASS: nothing is reported before the data has loaded");

assert.deepEqual(Object.keys(toggleWatch(list, co("Meta", 0, 2))), ["Stripe"]);
for (const bad of ["{broken", "[1]", "null"]) assert.deepEqual(loadWatchlist(store(bad)), {});
assert.deepEqual(loadWatchlist({ getItem() { throw new Error("blocked"); } }), {});
console.log("PASS: unwatch, damaged and blocked storage");

{
  // An older version counted ads. 84 ads being 50 jobs is not a loss of 34.
  const old = { Acme: { hiring: 84, layoffs: 0 }, ...toggleWatch({}, co("New", 5)) };
  const now = [co("Acme", 50, 1), co("New", 7)];
  const fixed = renewed(old, now);
  assert.deepEqual(changesSince(fixed, now).map((r) => [r.company, r.hiringDelta, r.layoffsDelta]), [["Acme", 0, 1], ["New", 2, 0]]);
  assert.equal(renewed(fixed, now), fixed);
  assert.equal(renewed(old, []), old);
  console.log("PASS: counts of an older version are taken anew");
}

import { fullPlace, groupByCompany, placeName, spotName } from "../src/place.js";
assert.equal(placeName({ city: "Paris", region: "TX", country: "US" }), "Paris, TX");
assert.equal(placeName({ city: "Berlin, Berlin, Germany", country: "DE" }), "Berlin, Germany");
assert.equal(placeName({ city: "London, gb", country: "GB" }), "London, GB");
assert.deepEqual([{ city: "London, United Kingdom", country: "GB" }, { city: "Paris", region: "TX", country: "US" }, { country: "PL" }]
  .map(fullPlace), ["London, United Kingdom", "Paris, TX, United States", "Poland"]);
const namesakes = ["Paris", "Berlin", "Berlin", "Berlin; Paris"].map((city) => ({ city, country: "DE" }));
assert.equal(spotName(namesakes), "Berlin, DE");
assert.equal(placeName({ city: "Taipei, Taiwan", country: "TW" }), "Taipei, Taiwan");
assert.equal(spotName([{ city: "Remote - Poland", country: "PL", precision: "country" }]), "Poland, city not stated");
assert.deepEqual(groupByCompany([{ company: "B" }, { company: "A" }, { company: "A" }]).map((g) => [g.company, g.events.length]),
  [["A", 2], ["B", 1]]);
console.log("PASS: events lying on one point are listed by company");
