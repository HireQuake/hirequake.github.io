// Every event on the map, held in the browser. The server sends them once in
// a compact form (/api/map, or map.json on the static site); filtering, lists
// and totals are then worked out here, so both ways of hosting behave alike.
import { facesUs } from "./globe.js";
import { countryName } from "./format.js";
import { spotName } from "./place.js";
import { USUAL_AGE } from "./urlState.js";
import { LEVELS, ROLES, WORKPLACES } from "./roles.js";

const DAY = 86_400_000;
const ZOMBIE_DAYS = 90; // as VERY_OLD in backend/app/standing.py
const CONFIDENCE = { demo: 0, low: 0, medium: 1, high: 2 };

const APPROXIMATE = new Set(["county", "state", "country"]);

/** A column as sent: a list, or for a mostly empty one only the filled places. */
function column(sent, count) {
  if (Array.isArray(sent)) return sent;
  const full = new Array(count).fill(null);
  let i = 0;
  sent.at.forEach((step, n) => { full[i += step] = sent.is[n]; });
  return full;
}

/**
 * The events of a download, see _columns in backend/app/routers/events.py.
 *
 * An event is only its number; the fields are looked up in the columns. As an
 * object with fields of its own each took 1.7 KB, and all of them 420 MB.
 */
export function decode({ count, shared, places, columns }) {
  const get = {};
  for (const [name, sent] of Object.entries(columns)) {
    const values = column(sent, count);
    const table = shared[name];
    if (name === "skills") get.skills = (i) => (values[i] ? values[i].map((v) => table[v]) : []);
    else if (name === "date") {
      let at = 0;
      const time = Float64Array.from(values, (step) => (step === null ? NaN : (at -= step) * 1000));
      get.t = (i) => time[i];
    } else if (name === "place") {
      for (const [field, list] of Object.entries(places)) get[field] = (i) => list[values[i]];
      const wide = places.precision.map((p) => APPROXIMATE.has(p)); // only the middle of a district, state or country is known
      get.approximate = (i) => wide[values[i]];
    } else get[name] = table ? (i) => (values[i] === null ? null : table[values[i]]) : (i) => values[i];
  }
  const inPlaces = new Map(); // job number -> in how many places it is open
  for (let i = 0; i < count; i++) {
    const job = get.job(i);
    if (job !== null) inPlaces.set(job, (inPlaces.get(job) || 0) + 1);
  }
  get.places = (i) => inPlaces.get(get.job(i)) || 1;

  class Event { constructor(i) { this.i = i; } }
  for (const [name, read] of Object.entries(get)) Object.defineProperty(Event.prototype, name, { get() { return read(this.i); } });
  return Array.from({ length: count }, (_, i) => new Event(i));
}

/** The bubbles of the first picture, in the form of groupSpots but without their events. */
export const earlySpots = ({ spots }) =>
  spots.map(([lat, lon, approximate, jobs, layoffs]) => ({ lat, lon, approximate: Boolean(approximate), jobs, layoffs, events: [] }));

// A job open in several cities is an icon in each and shares its number in
// `job`. Everything that counts or lists jobs takes it once.
const jobId = (e) => (e.job === null || e.job === undefined ? `e${e.id}` : e.job);

export function uniqueJobs(events) {
  const seen = new Set();
  return events.filter((e) => {
    const key = jobId(e);
    if (seen.has(key)) return false;
    seen.add(key);
    return true;
  });
}

/** The other places of the same job. */
export const elsewhere = (events, event) =>
  (event.places > 1 ? events.filter((e) => e.job === event.job && e.id !== event.id) : []);

export function filterEvents(events, f, now = Date.now()) {
  const since = f.days ? now - f.days * DAY : -Infinity;
  const level = CONFIDENCE[f.minConfidence] ?? -1;
  const jobFits = (e) =>
    (!f.roles.length || f.roles.includes(e.role)) &&
    (!f.levels.length || f.levels.includes(e.level)) &&
    (!f.since || e.t > f.since) &&
    (!f.workplaces.length || f.workplaces.includes(e.workplace)) &&
    // Every chosen skill, not any: a second one narrows the search.
    f.skills.every((s) => e.skills.includes(s)) &&
    (!f.noZombies || !(e.t < now - ZOMBIE_DAYS * DAY)) && // an unknown date (NaN) stays
    (!f.withSalary || e.salary_min !== null);
  return events.filter((e) =>
    (e.kind === "hiring" ? f.showHiring && jobFits(e) : f.showLayoffs) &&
    (Number.isFinite(e.t)
      ? (e.kind !== "hiring" && f.days >= USUAL_AGE) || e.t >= since
      // Some sources do not tell when an open job was posted (NaN). It is shown unless a shorter period is chosen.
      : e.kind === "hiring" && (!f.days || f.days >= USUAL_AGE)) &&
    (!f.country || e.country === f.country) &&
    (level < 0 || (CONFIDENCE[e.confidence] ?? 0) >= level));
}

/** The filters as the server names a page for them, see job_pages.py; null when no page can match. */
export function pageKey(f) {
  const plain = !f.levels.length && !f.withSalary && !f.noZombies && !f.minConfidence && !f.since && f.showHiring;
  if (!plain || f.skills.length + f.roles.length > 1 || f.workplaces.some((w) => w !== "remote")) return null;
  const key = [f.skills[0], f.roles[0], f.workplaces[0], f.country].map((v) => v || "").join("|");
  return key === "|||" ? null : key;
}

export function activeFilters(f, usualAge) {
  return f.roles.length + f.levels.length + f.workplaces.length + f.skills.length + [
    f.withSalary, f.noZombies, f.country, f.minConfidence, f.days !== usualAge, !f.showHiring, !f.showLayoffs,
  ].filter(Boolean).length;
}

export function inBounds(events, bbox, horizon) {
  if (!bbox) return events;
  if (horizon) events = events.filter((e) => facesUs(e, horizon)); // the far side of the globe
  const [west, south, east, north] = bbox;
  // The map can be dragged past the date line, where longitudes go beyond 180.
  return events.filter(({ lat, lon }) =>
    lat >= south && lat <= north && [lon, lon - 360, lon + 360].some((x) => x >= west && x <= east));
}

/** One entry per place: a city is one point, however many jobs it has. */
export function groupSpots(events) {
  const spots = new Map();
  for (const e of events) {
    const key = `${e.lat},${e.lon}`;
    let spot = spots.get(key);
    if (!spot) {
      spots.set(key, spot = { lat: e.lat, lon: e.lon, approximate: e.approximate, jobs: 0, layoffs: 0, events: [] });
    }
    // A town in the middle of a state shares its point with the whole state.
    spot.approximate &&= e.approximate;
    spot.events.push(e);
    spot[e.kind === "hiring" ? "jobs" : "layoffs"] += 1;
  }
  return [...spots.values()];
}

const GOLDEN_ANGLE = Math.PI * (3 - Math.sqrt(5));
const SPACING = 0.0045; // degrees between neighbours, about 500 m
const REACH = 0.2; // degrees; San Francisco's thousands of jobs would cover the whole bay

// Closer together in the largest cities. In steps, so that most new jobs do
// not move the others.
const spacing = (n) => Math.min(SPACING, REACH / Math.sqrt(2 ** Math.ceil(Math.log2(n))));

/**
 * A place for each event around its city, id -> [lon, lat].
 *
 * The sources name a city, not an address, so its jobs would lie on top of
 * each other. They are laid out as a sunflower instead, oldest in the middle:
 * a new job then never moves the others.
 */
export function swarm(spots) {
  const at = new Map();
  for (const { lat, lon, approximate, events } of spots) {
    if (approximate) continue;
    const stretch = 1 / Math.max(0.2, Math.cos((lat * Math.PI) / 180));
    const step = spacing(events.length);
    const oldestFirst = [...events].sort((a, b) => (a.t || 0) - (b.t || 0) || a.id - b.id);
    oldestFirst.forEach((e, i) => {
      const r = step * Math.sqrt(i);
      const angle = i * GOLDEN_ANGLE;
      at.set(e.id, [lon + r * Math.cos(angle) * stretch, lat + r * Math.sin(angle)]);
    });
  }
  return at;
}

// --- replay -----------------------------------------------------------------

export function timeRange(events, longest = Infinity) {
  let min = Infinity;
  let max = -Infinity;
  for (const { t } of events) {
    if (!Number.isFinite(t)) continue;
    if (t < min) min = t;
    if (t > max) max = t;
  }
  min = Math.max(min, max - longest);
  return max > min && Number.isFinite(min) ? [min, max] : null;
}

export const upTo = (events, t) => events.filter((e) => e.t <= t);

// --- lists ------------------------------------------------------------------

const tally = (events, key) => {
  const groups = new Map();
  for (const e of events) {
    const k = key(e);
    if (!k) continue;
    const g = groups.get(k) || { key: k, ids: new Set(), layoffs: 0, sample: e };
    if (e.kind === "hiring") g.ids.add(jobId(e));
    else g.layoffs += 1;
    groups.set(k, g);
  }
  return [...groups.values()].map(({ ids, ...g }) => ({ ...g, jobs: ids.size })).sort((a, b) => b.jobs + b.layoffs - a.jobs - a.layoffs || (a.key < b.key ? -1 : 1));
};

export const topBy = {
  companies: (events) => tally(events, (e) => e.company),
  // By position: "San Francisco, CA" and "San Francisco, California" are one.
  cities: (events) => groupSpots(events).filter((s) => !s.approximate)
    .map((s) => ({ key: `${s.lat},${s.lon}`, name: spotName(s.events), jobs: s.jobs, layoffs: s.layoffs, sample: s.events[0] }))
    .sort((a, b) => b.jobs + b.layoffs - a.jobs - a.layoffs || (a.name < b.name ? -1 : 1)),
  countries: (events) => tally(events, (e) => e.country),
};

/** Jobs per role, and the middle of the published US dollar salaries. */
export function roleStats(events) {
  const roles = new Map();
  for (const e of uniqueJobs(events)) {
    if (e.kind !== "hiring") continue;
    const r = roles.get(e.role) || { role: e.role, jobs: 0, pay: [] };
    r.jobs += 1;
    if (e.currency === "USD" && e.period === "year") r.pay.push((e.salary_min + e.salary_max) / 2);
    roles.set(e.role, r);
  }
  return [...roles.values()]
    .map(({ role, jobs, pay }) => {
      pay.sort((a, b) => a - b);
      // A median of a handful of ads says nothing about the role.
      return { role, jobs, paid: pay.length, median: pay.length >= 20 ? pay[pay.length >> 1] : null };
    })
    .sort((a, b) => b.jobs - a.jobs);
}

/** Where these jobs are, and for each city what is wanted and how many people were let go. */
export const cityStats = (events) => groupSpots(events).filter((s) => !s.approximate)
  .map((s) => ({
    key: `${s.lat},${s.lon}`, name: spotName(s.events), jobs: s.jobs, events: s.events, roles: roleStats(s.events),
    people: s.events.reduce((sum, e) => sum + (e.kind === "layoff" ? e.headcount || 0 : 0), 0),
  }))
  .sort((a, b) => b.jobs - a.jobs || b.people - a.people || (a.name < b.name ? -1 : 1));

/** [{ skill, jobs }], the most wanted first. */
export function skillStats(events) {
  const counts = new Map();
  for (const e of uniqueJobs(events)) for (const s of e.skills) counts.set(s, (counts.get(s) || 0) + 1);
  return [...counts].map(([skill, jobs]) => ({ skill, jobs })).sort((a, b) => b.jobs - a.jobs || (a.skill < b.skill ? -1 : 1));
}

export function workplaceStats(events) {
  const counts = { remote: 0, hybrid: 0, onsite: 0, unknown: 0 };
  for (const e of uniqueJobs(events)) if (e.kind === "hiring") counts[e.workplace || "unknown"] += 1;
  return counts;
}

/** How long the open jobs have been posted. */
export function ageStats(events, now) {
  const days = uniqueJobs(events).filter((e) => e.kind === "hiring" && e.t <= now).map((e) => (now - e.t) / DAY).sort((a, b) => a - b);
  return {
    median: days.length ? Math.round(days[days.length >> 1]) : null,
    fresh: days.filter((d) => d <= 7).length,
    old: days.filter((d) => d > 90).length,
  };
}

export function companyDetail(events, name) {
  const wanted = name.toLowerCase();
  // ATOMS and Atoms are two employers; other capitals only help with a typed address.
  const exact = events.filter((e) => e.company === name);
  const own = exact.length ? exact : events.filter((e) => e.company.toLowerCase() === wanted);
  const layoffs = own.filter((e) => e.kind === "layoff").length;
  return {
    company: own[0]?.company ?? name, hiring_count: uniqueJobs(own).length - layoffs, layoff_count: layoffs, events: own,
  };
}

// --- search -----------------------------------------------------------------

/** What the search box can find, built once per download. */
export function searchIndex(events) {
  const entry = (type, label) => (g) => ({
    type, label: label(g), text: label(g).toLowerCase(), jobs: g.jobs, layoffs: g.layoffs, key: g.key, sample: g.sample,
  });
  return [
    ...skillStats(events).map(({ skill, jobs }) => ({ type: "skill", label: skill, text: skill.toLowerCase(), jobs, layoffs: 0, key: skill })),
    ...topBy.companies(events).map(entry("company", (g) => g.key)),
    ...topBy.countries(events).map((g) => ({
      ...entry("country", () => countryName(g.key))(g), also: ["en", "ru"].map((lang) => plain(countryName(g.key, lang))),
    })),
    ...topBy.cities(events).map(entry("city", (g) => g.name)),
  ];
}

const NOTHING = { days: USUAL_AGE, minConfidence: "", showHiring: true, showLayoffs: false, roles: [], levels: [], workplaces: [], skills: [], country: "" };
// Words for a filter that are not the filter's own name.
const WORDS = {
  remote: ["workplaces", "remote"], hybrid: ["workplaces", "hybrid"], "on site": ["workplaces", "onsite"], onsite: ["workplaces", "onsite"],
  intern: ["levels", "intern"], internship: ["levels", "intern"], trainee: ["levels", "intern"], junior: ["levels", "junior"],
  graduate: ["levels", "junior"], senior: ["levels", "senior"], staff: ["levels", "staff"], principal: ["levels", "staff"],
  lead: ["levels", "lead"], manager: ["levels", "lead"], ai: ["roles", "ai"], data: ["roles", "data"], cloud: ["roles", "infra"],
  devops: ["roles", "infra"], security: ["roles", "security"], design: ["roles", "design"], designer: ["roles", "design"],
  product: ["roles", "product"], testing: ["roles", "qa"], qa: ["roles", "qa"], hardware: ["roles", "hardware"],
  support: ["roles", "support"], usa: ["country", "US"], us: ["country", "US"], uk: ["country", "GB"], uae: ["country", "AE"],
};
// The interface in Russian does not stop anybody from typing in English, so
// both are always understood.
Object.assign(WORDS, {
  "удаленно": WORDS.remote, "удаленка": WORDS.remote, "удаленная": WORDS.remote, "гибрид": WORDS.hybrid, "офис": WORDS.onsite, "в офисе": WORDS.onsite,
  "стажер": WORDS.intern, "стажировка": WORDS.intern, "джуниор": WORDS.junior, "сеньор": WORDS.senior, "лид": WORDS.lead, "руководитель": WORDS.lead,
  "ии": WORDS.ai, "данные": WORDS.data, "облака": WORDS.cloud, "безопасность": WORDS.security, "дизайн": WORDS.design, "дизайнер": WORDS.design,
  "продукт": WORDS.product, "тестирование": WORDS.qa, "тестировщик": WORDS.qa, "железо": WORDS.hardware, "поддержка": WORDS.support,
  "разработка": ["roles", "software"], "разработчик": ["roles", "software"],
});
const plain = (text) => text.toLowerCase().replaceAll("ё", "е");
// "в Германии" is Германия: Russian names are compared without their ending.
const stem = (text) => (/[а-я]/.test(text) && text.length > 4 ? text.replace(/[аеийоуыэюя]+$/, "") : text);
const LONGEST = 4; // words in one name: "united arab emirates", "salt lake city, us"
const FILLER = new Set(["in", "and", "jobs", "job", "with", "for", "в", "на", "и", "с", "для", "работа", "вакансии", "вакансия"]);

/**
 * "remote junior python germany" as filters, or null when a word is not
 * understood: half of a wish would show the wrong jobs.
 */
export function understand(index, query) {
  const words = plain(query.trim()).split(/[\s,]+/).filter((w) => w && !FILLER.has(w));
  const filters = {};
  const names = [];
  let city = null;
  const byName = (name, type) => index.find((x) => x.type === type && (x.text === name || x.also?.some((other) => stem(other) === stem(name))));
  for (let i = 0; i < words.length;) {
    let used = 0;
    for (let n = Math.min(LONGEST, words.length - i); n > 0 && !used; n--) {
      const name = words.slice(i, i + n).join(" ");
      const [key, value] = WORDS[name] || [];
      const skill = byName(name, "skill");
      const country = key === "country" ? value : byName(name, "country")?.key;
      const town = !city && index.find((x) => x.type === "city" && x.text.split(",")[0] === name);
      if (skill) { filters.skills = [...(filters.skills || []), skill.key]; names.push(skill.label); }
      else if (country && !filters.country) { filters.country = country; names.push(countryName(country)); }
      else if (key && key !== "country") {
        filters[key] = [...(filters[key] || []), value];
        names.push({ workplaces: WORKPLACES, levels: LEVELS }[key]?.[value] || ROLES[value].name);
      } else if (town) { city = town.sample; names.push(town.label); } else continue;
      used = n;
    }
    if (!used) return null;
    i += used;
  }
  return names.length ? { filters, city, label: names.join(" · ") } : null;
}

export function search(index, events, query, limit = 9) {
  const q = plain(query.trim());
  if (q.length < 2) return [];
  // "Go" means the language before Google, "Java" itself before JavaScript.
  const texts = (x) => [x.text, ...(x.also || [])];
  const rank = (x) => (texts(x).includes(q) ? 0 : texts(x).some((text) => text.startsWith(q)) ? 1 : 2);
  const found = index.filter((x) => texts(x).some((text) => text.includes(q))).sort((a, b) => rank(a) - rank(b)).slice(0, limit - 3);
  const words = q.split(/\s+/);
  const wish = understand(index, q);
  // One skill, country or city is in the list already.
  if (wish && (wish.label.includes(" · ") || wish.filters.workplaces || wish.filters.levels || wish.filters.roles)) {
    const all = filterEvents(events, { ...NOTHING, ...wish.filters });
    const fits = wish.city ? all.filter((e) => e.lat === wish.city.lat && e.lon === wish.city.lon) : all;
    found.unshift({ type: "filters", key: q, label: wish.label, jobs: uniqueJobs(fits).length, layoffs: 0, ...wish });
  }
  const listed = new Set();
  for (const e of events) {
    if (found.length >= limit) break;
    if (e.kind !== "hiring" || listed.has(jobId(e))) continue;
    // "python berlin": each word may be in the title, a skill, the city or the company.
    const title = (e.title || "").toLowerCase();
    if (!words.every((w) => title.includes(w))) {
      if (words.length < 2) continue;
      const skills = e.skills.map((s) => s.toLowerCase());
      const about = `${title} ${e.city || ""} ${countryName(e.country)} ${e.company}`.toLowerCase();
      if (!words.every((w) => skills.includes(w) || about.includes(w))) continue;
    }
    listed.add(jobId(e));
    found.push({ type: "job", label: e.title, event: e });
  }
  return found;
}
