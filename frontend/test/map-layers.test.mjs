/**
 * MapLibre does not throw on an invalid layer: it logs an error and leaves the
 * layer out. That is how the map lost all its dots without any test noticing,
 * so the layers are checked with the validator MapLibre itself uses.
 *
 * Run: node test/map-layers.test.mjs
 */
import assert from "node:assert/strict";
import { validateStyleMin } from "@maplibre/maplibre-gl-style-spec";
import { addDataLayers, buildColumns, buildGrowth, buildIcons, buildPlaces, covers, NO_CHANGE, roomAround, showMode, SWARM_ZOOM } from "../src/mapLayers.js";
import { groupSpots, swarm } from "../src/dataset.js";

const style = {
  version: 8, glyphs: "https://example.com/{fontstack}/{range}.pbf", sources: {}, layers: [],
};
const map = {
  addSource: (id, source) => { style.sources[id] = source; },
  addLayer: (layer) => { style.layers.push(layer); },
};
addDataLayers(map);

assert.deepEqual(validateStyleMin(style).map((e) => e.message), []);
console.log("PASS: MapLibre accepts every data layer");

const layer = (id) => style.layers.find((l) => l.id === id);
assert.ok(layer("bubbles").maxzoom > SWARM_ZOOM && layer("bubbles").maxzoom < SWARM_ZOOM + 1);
assert.equal(layer("icons").minzoom, SWARM_ZOOM);
assert.ok(style.sources.cities.clusterMaxZoom < SWARM_ZOOM);
console.log("PASS: icons take over while the bubbles fade");

const event = (id, props) => ({ id, kind: "hiring", role: "ai", lat: 1, lon: 1, t: 0, confidence: "high", ...props });
const spots = groupSpots([event(1), event(2, { kind: "layoff" }), event(3, { lat: 2, approximate: true })]);
const { cities, areas } = buildPlaces(spots);
const icons = buildIcons(spots, swarm(spots), 0, [0, 0, 3, 3]);
assert.deepEqual(cities.features.map((f) => f.properties), [{ index: 0, jobs: 1, layoffs: 1 }]);
assert.deepEqual(areas.features.map((f) => f.properties), [{ index: 1, jobs: 1, layoffs: 0 }]);
assert.deepEqual(icons.features.map((f) => f.properties.icon), ["ai", "layoff"]);
console.log("PASS: every event is either an icon or counted in an area");

{
  const drawn = (box) => buildIcons(spots, swarm(spots), 0, box).features.length;
  assert.deepEqual([drawn([0, 0, 3, 3]), drawn([10, 0, 13, 3]), drawn([360, 0, 363, 3]), drawn([1.4, 0, 3, 3])], [2, 0, 2, 2]);
  const room = roomAround([10, 10, 20, 20]);
  assert.deepEqual(room, [0, 0, 30, 30]);
  assert.ok(covers(room, [1, 1, 29, 29]) && !covers(room, [-1, 1, 5, 5]) && !covers(null, room));
  console.log("PASS: icons are made for the visible part only");
}

{
  const place = (lon, lat, jobs, layoffs, approximate) => ({ lon, lat, jobs, layoffs, approximate, events: [] });
  const towns = [place(13.4, 52.5, 90, 10), place(13.1, 52.4, 5, 0), place(2.35, 48.85, 0, 4), place(10, 51, 7, 0, true)];
  const far = buildColumns(towns, 3).features;
  const berlin = far.filter((f) => f.properties.index === 0);
  assert.deepEqual(berlin.map((f) => [f.properties.jobs, f.properties.layoffs, f.properties.places]), [[95, 10, 2], [95, 10, 2]]);
  assert.equal(berlin[0].properties.height, berlin[1].properties.base); // red stands on green
  assert.equal(far.filter((f) => f.properties.index === 2).length, 1);  // no green part without jobs
  assert.ok(!far.some((f) => f.properties.index === 3));                // a country has no place to stand
  assert.ok(buildColumns(towns, 7).features.some((f) => f.properties.index === 1)); // close up they are two
  const [first] = far[0].geometry.coordinates;
  assert.deepEqual(first[0], first.at(-1));
  assert.ok(first.flat().every(Number.isFinite));

  const seen = {};
  const switchMap = { setLayoutProperty: (id, _, value) => { assert.ok(layer(id)); seen[id] = value; } };
  const shown = (mode) => { showMode(switchMap, mode); return Object.keys(seen).filter((id) => seen[id] === "visible").sort(); };
  assert.deepEqual(shown("columns"), ["area-counts", "areas", "columns", "icons"]);
  assert.deepEqual(shown("growth"), ["growth", "growth-counts"]);
  assert.deepEqual(shown("places"), ["area-counts", "areas", "bubble-counts", "bubbles", "icons"]);
  console.log("PASS: columns add up their places, layoffs on top");
}

{
  const { expression } = await import("@maplibre/maplibre-gl-style-spec");
  const made = expression.createExpression(layer("growth").paint["circle-color"]);
  assert.equal(made.result, "success");
  const color = (then, net) => made.value.evaluate({ zoom: 3 }, buildGrowth([{ lat: 1, lon: 1, then, net, opened: 0, closed: 0 }]).features[0]);
  assert.deepEqual([color(10, 5), color(10, -5), color(10, 2), color(1000, 15), color(0, 6)], ["#2ecc71", "#ff5c4d", NO_CHANGE, NO_CHANGE, "#2ecc71"]);
  console.log("PASS: growth is green, shrinking red, and a small change neither");
}
