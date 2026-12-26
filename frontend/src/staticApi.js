// The map without a server.
//
// A scheduled job writes the API's answers to JSON files (backend
// app/export_static.py). This module serves the same calls as serverApi.js
// from those files. No import.meta here, so it can be tested in plain Node.

import { utcMs } from "./format.js";

const DAY_MS = 86_400_000;

// Same limits as backend/app/routers/meta.py.
const DEGRADED_AFTER_HOURS = 26;
const DEAD_AFTER_HOURS = 96;

// The files say how healthy the sources were when they were written. If the
// job that writes them stops, that answer stays "healthy" forever, so the age
// is worked out again at viewing time.
export function refreshHealth(health, now = Date.now()) {
  const sources = health.sources.map((s) => {
    const succeeded = utcMs(s.last_success_at);
    if (!Number.isFinite(succeeded)) return s;
    const hours = (now - succeeded) / 3_600_000;
    let status = "healthy";
    if (hours > DEAD_AFTER_HOURS) status = "dead";
    else if (hours > DEGRADED_AFTER_HOURS || s.consecutive_failures > 0) status = "degraded";
    return { ...s, hours_since_success: Math.round(hours * 10) / 10, status };
  });
  const has = (status) => sources.some((s) => s.status === status);
  const overall = has("dead") ? "dead" : has("degraded") ? "degraded" : health.overall;
  return { ...health, sources, overall };
}

export function companyTimeline({ start, days, counts }, name) {
  if (!counts[name]) return null;
  const first = Date.parse(`${start}T00:00:00Z`);
  const series = counts[name].map((open_postings, i) => ({
    date: new Date(first + i * DAY_MS).toISOString().slice(0, 10),
    open_postings,
  }));
  return { company: name, days, series };
}

export function createStaticApi(base, fetchImpl = (...args) => fetch(...args)) {
  const cache = new Map();
  function load(name) {
    if (!cache.has(name)) {
      const request = fetchImpl(`${base}/${name}.json`).then((res) => {
        if (!res.ok) throw new Error(`data file ${name}: ${res.status}`);
        return res.json();
      });
      // A failed download must not be remembered as the answer.
      request.catch(() => cache.delete(name));
      cache.set(name, request);
    }
    return cache.get(name);
  }

  return {
    buildExportUrl: () => `${base}/events.csv`,
    fetchOverview: () => {
      cache.clear(); // asked again every few minutes to pick up a new export
      return load("overview");
    },
    fetchMap: () => {
      const request = load("map");
      cache.delete("map"); // 30 MB that are not needed once unpacked
      return request;
    },
    fetchLinks: () => load("links"),
    fetchSearchPages: () => load("search-pages"),
    fetchDelta: (days) => load(`delta-${days}`),
    fetchMeta: () => load("meta"),
    fetchCompanies: () => load("companies"),
    fetchSourceHealth: async () => refreshHealth(await load("sources")),
    fetchCompanyTimeline: async (name) => companyTimeline(await load("timelines"), name),
    fetchTrends: async () => (await load("trends"))[365],
  };
}
