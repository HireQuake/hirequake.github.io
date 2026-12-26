// The layers drawn on top of the basemap, and the features they draw.
// Separate from MapView.jsx so a test can check them against MapLibre's own
// rules without a browser.
import { iconName } from "./roles.js";

export const BG = "#0b0f14";
export const HIRING = "#2ecc71";
export const LAYOFF = "#ff5c4d";

// Below this zoom a place is one bubble with a number; from here on every
// job is an icon of its own.
export const SWARM_ZOOM = 7;

const DAY = 86_400_000;
const point = (coordinates, properties) => ({
  type: "Feature", geometry: { type: "Point", coordinates }, properties,
});
const collection = (features) => ({ type: "FeatureCollection", features });

/** The places: cities, and areas where only the country or state is known. */
export function buildPlaces(spots) {
  const cities = [];
  const areas = [];
  spots.forEach((spot, index) => {
    (spot.approximate ? areas : cities).push(
      point([spot.lon, spot.lat], { index, jobs: spot.jobs, layoffs: spot.layoffs }));
  });
  return { cities: collection(cities), areas: collection(areas) };
}

export const ICONS_FROM = SWARM_ZOOM - 0.7; // a little before they are seen
const SPREAD = 0.6; // degrees; how far the jobs of a large city reach from its point

/** The box [west, south, east, north] with as much again on every side, so that a short move needs nothing new. */
export function roomAround([west, south, east, north]) {
  const [w, h] = [east - west, north - south];
  return [west - w, south - h, east + w, north + h];
}
export const covers = (box, [west, south, east, north]) =>
  Boolean(box) && box[0] <= west && box[1] <= south && box[2] >= east && box[3] >= north;

/** One icon for each job inside the box. All 200,000 at once cost a phone more memory than the rest of the page. */
export function buildIcons(spots, positions, now, [west, south, east, north]) {
  const icons = [];
  for (const spot of spots) {
    if (spot.approximate || spot.lat < south - SPREAD || spot.lat > north + SPREAD) continue;
    // Dragged past the date line, longitudes go beyond 180.
    if (![spot.lon, spot.lon - 360, spot.lon + 360].some((x) => x >= west - SPREAD && x <= east + SPREAD)) continue;
    for (const e of spot.events) {
      const at = positions.get(e.id);
      if (!at) continue;
      const days = (now - e.t) / DAY;
      const age = days <= 7 ? 1 : days <= 45 ? 0.8 : 0.5; // fresh ones shine
      icons.push(point(at, {
        id: e.id, icon: iconName(e), t: e.t || 0, fade: e.confidence === "low" ? 0.4 : age,
      }));
    }
  }
  return collection(icons);
}

// --- columns ----------------------------------------------------------------

const TILE = 512;               // px of the whole world at zoom 0
const CELL = 15;                // px between two columns
const THICK = 5;                // px from the middle to a corner
const TALL = 2.4;               // px per square root of a job
const EARTH = 40_075_016;       // metres around the equator
const RAD = Math.PI / 180;
const toX = (lon) => (lon + 180) / 360;
const toY = (lat) => 0.5 - Math.log(Math.tan(Math.PI / 4 + (lat * RAD) / 2)) / (2 * Math.PI);
const toLat = (y) => Math.atan(Math.sinh(Math.PI * (1 - 2 * y))) / RAD;

/**
 * The cities as columns: green for jobs, red on top for layoffs, as high as
 * the root of their number. Neighbours closer than a column is wide are one,
 * standing at the largest. Sizes are those of the given zoom, so this is
 * worked out again after zooming.
 */
export function buildColumns(spots, zoom) {
  const px = 1 / (TILE * 2 ** zoom);      // of the width of the world
  const cells = new Map();
  spots.forEach((spot, index) => {
    if (spot.approximate) return;
    const key = `${Math.floor(toX(spot.lon) / (CELL * px))}:${Math.floor(toY(spot.lat) / (CELL * px))}`;
    const cell = cells.get(key) || { jobs: 0, layoffs: 0, places: 0, most: -1 };
    const all = spot.jobs + spot.layoffs;
    if (all > cell.most) Object.assign(cell, { most: all, index, lon: spot.lon, lat: spot.lat });
    cell.jobs += spot.jobs;
    cell.layoffs += spot.layoffs;
    cell.places += 1;
    cells.set(key, cell);
  });
  const features = [];
  for (const { jobs, layoffs, places, index, lon, lat } of cells.values()) {
    const ring = [];
    for (let corner = 0; corner <= 6; corner++) {
      const angle = ((corner % 6) * Math.PI) / 3;
      ring.push([(toX(lon) + Math.cos(angle) * THICK * px) * 360 - 180, toLat(toY(lat) + Math.sin(angle) * THICK * px)]);
    }
    const all = jobs + layoffs;
    const top = Math.max(3, TALL * Math.sqrt(all)) * px * EARTH * Math.cos(lat * RAD);
    const green = (top * jobs) / all;
    for (const [color, base, height] of [[HIRING, 0, green], [LAYOFF, green, top]]) {
      if (height > base) {
        features.push({
          type: "Feature", geometry: { type: "Polygon", coordinates: [ring] }, properties: { color, base, height, jobs, layoffs, places, index },
        });
      }
    }
  }
  return collection(features);
}

const DRAWN = {
  places: ["bubbles", "bubble-counts", "areas", "area-counts", "icons"],
  columns: ["columns", "areas", "area-counts", "icons"],
  growth: ["growth", "growth-counts"],
};

/** What the map draws: bubbles ("places"), "columns", or the change of hiring ("growth"). */
export function showMode(map, mode) {
  for (const id of new Set(Object.values(DRAWN).flat())) map.setLayoutProperty(id, "visibility", DRAWN[mode].includes(id) ? "visible" : "none");
}

// --- growth -----------------------------------------------------------------

const FEW = 3;          // jobs: a smaller change is chance
const FLAT = 0.02;      // of the jobs: so is a smaller share

/** The cities of /api/delta. The change of a cluster is the sum of its cities. */
export const buildGrowth = (cities) => collection(cities.map((c, index) =>
  point([c.lon, c.lat], { index, then: c.then, net: c.net, opened: c.opened, closed: c.closed })));

const THEN = ["get", "then"];
const NET = ["get", "net"];
const LITTLE = ["<", ["abs", NET], ["max", FEW, ["*", FLAT, THEN]]];
const growthRadius = (scale) => ["interpolate", ["linear"], ["sqrt", ["max", THEN, ["+", THEN, NET]]],
  2, 5 * scale, 10, 11 * scale, 40, 20 * scale, 140, 34 * scale];
export const NO_CHANGE = "#7d8b98";

function addGrowth(map) {
  map.addSource("growth", {
    type: "geojson", data: collection([]), cluster: true, clusterRadius: 30, clusterMaxZoom: 9,
    clusterProperties: Object.fromEntries(["then", "net", "opened", "closed"].map((k) => [k, ["+", ["get", k]]])),
  });
  map.addLayer({
    id: "growth", type: "circle", source: "growth", layout: { visibility: "none" },
    paint: {
      "circle-radius": ["interpolate", ["linear"], ["zoom"], 1, growthRadius(0.85), 8, growthRadius(1.3)],
      "circle-color": ["case", LITTLE, NO_CHANGE, [">", NET, 0], HIRING, LAYOFF],
      "circle-opacity": ["case", LITTLE, 0.45, 0.82],
      "circle-stroke-color": BG, "circle-stroke-width": 1,
    },
  });
  map.addLayer({
    id: "growth-counts", type: "symbol", source: "growth",
    filter: [">=", ["max", THEN, ["+", THEN, NET]], 60],
    layout: {
      visibility: "none",
      "text-field": ["concat", ["case", [">", NET, 0], "+", ["<", NET, 0], "\u2212", ""], ["to-string", ["abs", NET]]],
      "text-font": ["Noto Sans Bold"], "text-size": 11, "symbol-sort-key": ["-", 0, THEN],
    },
    paint: { "text-color": BG },
  });
}

// Jobs decide the size and the number of a bubble; layoffs do where there are
// no jobs.
const JOBS = ["get", "jobs"];
const LAYOFFS = ["get", "layoffs"];
const HAS_JOBS = [">", JOBS, 0];
const COUNT = ["case", HAS_JOBS, JOBS, LAYOFFS];
const COLOR = ["case", HAS_JOBS, HIRING, LAYOFF];
const radius = (scale) => ["interpolate", ["linear"], ["sqrt", COUNT],
  1, 3.5 * scale, 5, 9 * scale, 20, 17 * scale, 60, 30 * scale];
// "zoom" is allowed only in the outermost expression. Nested deeper, MapLibre
// drops the layer and merely logs an error.
const RADIUS = ["interpolate", ["linear"], ["zoom"], 1, radius(0.85), SWARM_ZOOM, radius(1.25)];

// Around SWARM_ZOOM a bubble fades while its jobs appear, instead of one
// replacing the other at once.
const FADE = 0.5;
const fadeOut = (full) => ["interpolate", ["linear"], ["zoom"], SWARM_ZOOM, full, SWARM_ZOOM + FADE, 0];

/** The night side, a picture painted by MapView. Gone before a town fills the screen. */
function addNight(map, below) {
  map.addSource("night", {
    type: "image", url: CLEAR, coordinates: [[-180, NIGHT_EDGE], [180, NIGHT_EDGE], [180, -NIGHT_EDGE], [-180, -NIGHT_EDGE]],
  });
  map.addLayer({
    id: "night", type: "raster", source: "night", maxzoom: 7,
    paint: { "raster-opacity": ["interpolate", ["linear"], ["zoom"], 4, 1, 6.5, 0], "raster-fade-duration": 0 },
  }, below);
}
export const NIGHT_EDGE = 85.0511; // as far as a square world map goes
const CLEAR = "data:image/gif;base64,R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7";

export function addDataLayers(map, below) {
  const empty = collection([]);
  map.addSource("cities", {
    type: "geojson", data: empty, cluster: true, clusterRadius: 26, clusterMaxZoom: SWARM_ZOOM - 1,
    clusterProperties: { jobs: ["+", JOBS], layoffs: ["+", LAYOFFS] },
  });
  map.addSource("areas", { type: "geojson", data: empty });
  map.addSource("icons", { type: "geojson", data: empty });
  map.addSource("columns", { type: "geojson", data: empty });

  addNight(map, below);
  addGrowth(map);

  // Known only to a country, state or district: hollow, so it does not look
  // like something is happening at that very point.
  map.addLayer({
    id: "areas",
    type: "circle",
    source: "areas",
    paint: {
      "circle-radius": RADIUS,
      "circle-color": COLOR,
      "circle-opacity": 0.07,
      "circle-stroke-color": COLOR,
      "circle-stroke-opacity": 0.4,
      "circle-stroke-width": 1,
    },
  }, below);

  map.addLayer({
    id: "bubbles",
    type: "circle",
    source: "cities",
    maxzoom: SWARM_ZOOM + FADE,
    paint: {
      "circle-radius": RADIUS,
      "circle-color": COLOR,
      "circle-opacity": fadeOut(0.78),
      "circle-stroke-opacity": fadeOut(1),
      // A red edge on a green bubble: layoffs in the same place, the thicker
      // the larger their share.
      "circle-stroke-color": ["case", [">", LAYOFFS, 0], LAYOFF, BG],
      "circle-stroke-width": ["case", ["all", HAS_JOBS, [">", LAYOFFS, 0]],
        ["interpolate", ["linear"], ["/", LAYOFFS, ["max", JOBS, 1]], 0, 1.5, 1, 5], 1],
    },
  });

  for (const [id, source, extra, color, size] of [
    ["area-counts", "areas", {}, "#8fa3b0", 10],
    // Last, so that a city keeps its number where a country's would cover it.
    ["bubble-counts", "cities", { maxzoom: SWARM_ZOOM + 0.1 }, BG, 11],
  ]) {
    map.addLayer({
      id, type: "symbol", source, ...extra,
      filter: [">=", COUNT, 12],
      layout: {
        "text-field": ["case", [">=", COUNT, 1000],
          ["concat", ["to-string", ["/", ["round", ["/", COUNT, 100]], 10]], "k"], ["to-string", COUNT]],
        "text-font": ["Noto Sans Bold"],
        "text-size": size,
        "symbol-sort-key": ["-", 0, COUNT],
      },
      paint: { "text-color": color },
    });
  }

  map.addLayer({
    id: "columns",
    type: "fill-extrusion",
    source: "columns",
    maxzoom: SWARM_ZOOM + FADE,
    layout: { visibility: "none" },
    paint: {
      "fill-extrusion-color": ["get", "color"],
      "fill-extrusion-base": ["get", "base"],
      "fill-extrusion-height": ["get", "height"],
      "fill-extrusion-opacity": fadeOut(0.9),
    },
  });

  map.addLayer({
    id: "icons",
    type: "symbol",
    source: "icons",
    minzoom: SWARM_ZOOM,
    layout: {
      "icon-image": ["get", "icon"],
      "icon-size": ["interpolate", ["exponential", 1.4], ["zoom"], SWARM_ZOOM, 0.12, SWARM_ZOOM + FADE, 0.34, 10, 0.62, 13, 1],
      "icon-allow-overlap": true,
      "icon-ignore-placement": true,
      "symbol-sort-key": ["get", "t"], // the newest on top
    },
    paint: { "icon-opacity": ["interpolate", ["linear"], ["zoom"], SWARM_ZOOM, 0.1, SWARM_ZOOM + FADE, ["get", "fade"]] },
  }, below);
}
