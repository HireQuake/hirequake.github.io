// Companies the visitor follows. Kept in this browser only: no account, and
// nothing about who follows whom ever leaves the device.
//
// Each entry remembers the counts the visitor last saw, so the list can say
// what changed since then instead of repeating totals.

const KEY = "pulsemap.watchlist";

export function loadWatchlist(storage = globalThis.localStorage) {
  try {
    const stored = JSON.parse(storage.getItem(KEY));
    return stored && typeof stored === "object" && !Array.isArray(stored) ? stored : {};
  } catch {
    return {}; // private mode, blocked storage or a damaged entry
  }
}

export function saveWatchlist(list, storage = globalThis.localStorage) {
  try {
    storage.setItem(KEY, JSON.stringify(list));
  } catch {
    /* the list still works until the tab is closed */
  }
}

const UNIT = "jobs"; // what `hiring` counts; entries without it counted ads
const snapshot = (c) => ({ unit: UNIT, hiring: c?.hiring_count ?? 0, layoffs: c?.layoff_count ?? 0 });

export function toggleWatch(list, company) {
  const { [company.company]: existing, ...rest } = list;
  return existing ? rest : { ...list, [company.company]: snapshot(company) };
}

/** The list with entries of an older version counted anew; the same object when there are none. */
export function renewed(list, companies) {
  if (!companies.length || Object.values(list).every((seen) => seen.unit === UNIT)) return list;
  const byName = new Map(companies.map((c) => [c.company, c]));
  return Object.fromEntries(Object.entries(list).map(([name, seen]) =>
    [name, seen.unit === UNIT ? seen : { ...snapshot(byName.get(name)), layoffs: seen.layoffs }]));
}

export function changesSince(list, companies) {
  // Before the companies have loaded, every count would look like a fall to 0.
  if (!companies.length) return [];
  const byName = new Map(companies.map((c) => [c.company, c]));
  return Object.entries(list)
    .map(([company, seen]) => {
      const now = snapshot(byName.get(company));
      return { company, ...now, hiringDelta: now.hiring - seen.hiring, layoffsDelta: now.layoffs - seen.layoffs };
    })
    .sort((a, b) =>
      b.layoffsDelta - a.layoffsDelta ||
      Math.abs(b.hiringDelta) - Math.abs(a.hiringDelta) ||
      a.company.localeCompare(b.company));
}

export function markSeen(list, companies) {
  const byName = new Map(companies.map((c) => [c.company, c]));
  return Object.fromEntries(Object.keys(list).map((name) => [name, snapshot(byName.get(name))]));
}
