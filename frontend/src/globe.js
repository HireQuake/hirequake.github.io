// The arithmetic of the globe and of day and night. No map here, so that a
// test can check it.

const RAD = Math.PI / 180;
// MapLibre's camera is this many screen heights away from the ground.
const CAMERA = 1.5;

/** The zoom at which the whole globe fits into a screen of this size. */
export function globeZoom(width, height, lat, fill = width < height ? 0.46 : 0.39) {
  const a = (fill * Math.min(width, height)) / height; // wanted radius on the screen, in screen heights
  const r = (3 * a * a + Math.sqrt(9 * a ** 4 + 4 * CAMERA ** 4 * a * a)) / (2 * CAMERA ** 2);
  return Math.log2((r * height * 2 * Math.PI * Math.cos(lat * RAD)) / 512);
}

/** Cosine of the angle from the centre of the view to the edge of the globe. */
export function horizonCos({ lat, zoom, height }) {
  const radius = (512 * 2 ** zoom) / (2 * Math.PI) / Math.cos(lat * RAD);
  return radius / (radius + CAMERA * height);
}

/** Is the place on the side of the globe turned to us? */
export function facesUs({ lat, lon }, horizon) {
  const cos = Math.sin(lat * RAD) * Math.sin(horizon.lat * RAD)
    + Math.cos(lat * RAD) * Math.cos(horizon.lat * RAD) * Math.cos((lon - horizon.lon) * RAD);
  return cos >= horizon.cos;
}

/** The place from which most of the points are on our side: a company is open in California and in Singapore. */
export function bestView(points, most = 60) {
  const places = new Map();
  for (const [lon, lat] of points) {
    const place = places.get(`${lon},${lat}`) || { lon, lat, n: 0 };
    place.n += 1;
    places.set(`${lon},${lat}`, place);
  }
  const all = [...places.values()].sort((a, b) => b.n - a.n);
  const cos = Math.cos(65 * RAD); // a point at the very edge cannot be read
  let best = null;
  for (const c of all.slice(0, most)) {
    const seen = all.reduce((sum, p) => sum + (facesUs(p, { ...c, cos }) ? p.n : 0), 0);
    if (!best || seen > best.seen) best = { ...c, seen };
  }
  return [best.lon, best.lat];
}

/** Where the sun is overhead (the Astronomical Almanac's short formula, good to a fraction of a degree). */
export function sunAt(time) {
  const days = time / 86_400_000 - 10957.5; // since noon of 1 January 2000
  const mean = (357.528 + 0.9856003 * days) * RAD;
  const ecliptic = (280.46 + 0.9856474 * days + 1.915 * Math.sin(mean) + 0.02 * Math.sin(2 * mean)) * RAD;
  const tilt = 23.439 * RAD;
  const lat = Math.asin(Math.sin(tilt) * Math.sin(ecliptic)) / RAD;
  const ascension = Math.atan2(Math.cos(tilt) * Math.sin(ecliptic), Math.cos(ecliptic)) / RAD;
  const lon = ascension - (280.46062 + 360.98564737 * days);
  return { lat, lon: ((((lon + 180) % 360) + 360) % 360) - 180 };
}

/** 0 in daylight, 1 at night, in between at dusk (the sun up to 12 degrees below the horizon). */
export function darkness(lat, lon, sun) {
  const height = Math.asin(Math.sin(lat * RAD) * Math.sin(sun.lat * RAD)
    + Math.cos(lat * RAD) * Math.cos(sun.lat * RAD) * Math.cos((lon - sun.lon) * RAD)) / RAD;
  return Math.min(1, Math.max(0, -height / 12));
}
