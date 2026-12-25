// Run: node test/globe.test.mjs
import assert from "node:assert/strict";
import { bestView, darkness, facesUs, globeZoom, horizonCos, sunAt } from "../src/globe.js";
import { inBounds } from "../src/dataset.js";

const near = (a, b, by) => assert.ok(Math.abs(a - b) <= by, `${a} is not near ${b}`);

const june = sunAt(Date.UTC(2026, 5, 21, 12));
near(june.lat, 23.4, 0.1);
near(june.lon, 0.5, 1);
near(sunAt(Date.UTC(2026, 11, 21, 12)).lat, -23.4, 0.1);
near(sunAt(Date.UTC(2026, 2, 20, 14, 46)).lat, 0, 0.2);
near(sunAt(Date.UTC(2026, 5, 21, 0)).lon % 360, -179.5, 1.5);
console.log("PASS: the sun stands where the almanac says");

assert.equal(darkness(51.5, 0, june), 0);
assert.equal(darkness(-37.8, 145, june), 1);
const winter = sunAt(Date.UTC(2026, 11, 21, 12));
assert.equal(darkness(84, 15, winter), 1);  // polar night at noon
assert.equal(darkness(-85, 0, winter), 0);
console.log("PASS: night is where it is night");

const berlin = { lat: 52.5, lon: 13.4 };
const sydney = { lat: -33.9, lon: 151.2 };
const zoom = globeZoom(1360, 820, 35);
const horizon = { lat: 35, lon: -30, cos: horizonCos({ lat: 35, zoom, height: 820 }) };
assert.ok(facesUs(berlin, horizon));
assert.ok(!facesUs(sydney, horizon));
assert.deepEqual(inBounds([berlin, sydney], [-180, -90, 180, 90], horizon), [berlin]);
assert.equal(inBounds([berlin, sydney], [-180, -90, 180, 90], null).length, 2);
console.log("PASS: jobs behind the globe are not counted as on the screen");

assert.deepEqual(bestView([[-122, 37], [-122, 37], [-74, 40], [103, 1]]), [-122, 37]);
assert.deepEqual(bestView([[13, 52]]), [13, 52]);
console.log("PASS: a worldwide company opens where most of its jobs are");

assert.ok(globeZoom(390, 800, 35) < zoom);
console.log("PASS: a phone gets a smaller globe");
