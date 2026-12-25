// What a returning visitor needs: jobs they saved, and when they were here
// last. Kept in this browser only, like the watchlist.

const SAVED = "pulsemap.saved";
const VISIT = "pulsemap.visit";
const SAME_VISIT = 60 * 60_000; // a reload within an hour is still the same visit

const read = (key, storage) => { try { return JSON.parse(storage.getItem(key)); } catch { return null; } };
const write = (key, value, storage) => { try { storage.setItem(key, JSON.stringify(value)); } catch { /* until the tab is closed */ } };

/** Start of the previous visit, or null on the first one. Remembers this visit. */
export function previousVisit(now, storage = globalThis.localStorage) {
  const stored = read(VISIT, storage);
  const known = Number.isFinite(stored?.last) && stored.last <= now ? stored : null;
  if (known && now - known.last < SAME_VISIT) {
    write(VISIT, { last: now, before: known.before ?? null }, storage);
    return known.before ?? null;
  }
  write(VISIT, { last: now, before: known?.last ?? null }, storage);
  return known?.last ?? null;
}

export function loadSaved(storage = globalThis.localStorage) {
  const stored = read(SAVED, storage);
  return Array.isArray(stored) ? stored.filter((j) => j && j.id && j.company) : [];
}
export const storeSaved = (jobs, storage = globalThis.localStorage) => write(SAVED, jobs, storage);

/** The ad's own words are kept: once a company takes it down, the map no longer has them. */
export function toggleSaved(jobs, event, url, now = Date.now()) {
  if (jobs.some((j) => j.id === event.id)) return jobs.filter((j) => j.id !== event.id);
  const { id, company, title, city, region, country, kind, role } = event;
  return [{ id, company, title, city, region, country, kind, role, url: url || null, at: now }, ...jobs];
}

/** Saved jobs with the live ad next to them, or null when it is no longer listed. */
export function savedRows(jobs, events) {
  if (!jobs.length) return [];
  const byId = new Map(events.map((e) => [e.id, e]));
  return jobs.map((job) => ({ job, event: byId.get(job.id) || null }));
}

/** Events of `next` that were not in `before`: they arrived while the page was open. */
export function arrivedSince(before, next) {
  if (!before.length) return [];
  const known = new Set(before.map((e) => e.id));
  return next.filter((e) => !known.has(e.id));
}
