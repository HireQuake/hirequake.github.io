import { countryName } from "./format.js";
import { t } from "./i18n.js";

// "Paris, TX", not "Paris, US": the state is what tells namesakes apart. Job
// boards often write the whole address into the city field ("Berlin, Berlin,
// Germany", "London, gb"); that is only tidied up.
export function placeName({ city, region, country }) {
  if (!city?.includes(",")) return [city, country === "US" && region ? region : country].filter(Boolean).join(", ");
  const parts = city.split(",").map((part) => part.trim());
  // "United States, Washington, Redmond" and "US, CA, Santa Clara" begin with the country.
  if (parts.length > 1 && country && [country, countryName(country, "en")].includes(parts[0]) && parts.at(-1) !== parts[0]) parts.reverse();
  return parts
    .map((part, i) => (i && /^[a-z]{2}$/.test(part) ? part.toUpperCase() : part))
    .filter((part, i, all) => part && part !== all[i - 1])
    .join(", ");
}

/** "Berlin, DE +5" for a job open in six places. */
export const placesText = (event) => `${placeName(event)}${event.places > 1 ? ` +${event.places - 1}` : ""}`;

/** The same with the country spelled out, unless the text already ends in it. */
export function fullPlace(event) {
  const name = placeName(event);
  if (!event.country) return name || "—";
  const country = countryName(event.country);
  const short = name.replace(new RegExp(`, (${event.country}|${country}|${countryName(event.country, "en")}|USA)$`), "");
  return short && ![country, countryName(event.country, "en"), event.country].includes(short) ? `${short}, ${country}` : country;
}

/** Companies at one spot, the largest group first. */
export function groupByCompany(events) {
  const groups = new Map();
  for (const event of events) {
    if (!groups.has(event.company)) groups.set(event.company, []);
    groups.get(event.company).push(event);
  }
  return [...groups]
    .map(([company, list]) => ({ company, events: list }))
    .sort((a, b) => b.events.length - a.events.length || a.company.localeCompare(b.company));
}

/** What to call the spot: the wording most of its events use. */
export function spotName(events) {
  const { precision, country, region } = events[0];
  if (precision === "country") return t("{place}, city not stated", { place: countryName(country) });
  if (precision === "state") return t("{place}, town not placed", { place: region || countryName(country) });
  const uses = new Map();
  for (const e of events) {
    const name = placeName(e);
    // A list of several cities names more than this spot.
    if (name && !/[;|/]/.test(name)) uses.set(name, (uses.get(name) || 0) + 1);
  }
  const [best] = [...uses].sort((a, b) => b[1] - a[1] || a[0].length - b[0].length);
  return best?.[0] || placeName(events[0]) || t("Here");
}

/** The bubble of a city whose coordinates come rounded, as in /api/delta. */
export function nearestSpot(spots, { lat, lon }) {
  let best = null;
  let least = 0.03; // degrees, about 3 km
  for (const s of spots) {
    const away = Math.max(Math.abs(s.lat - lat), Math.abs(s.lon - lon));
    if (!s.approximate && away < least) [best, least] = [s, away];
  }
  return best;
}
