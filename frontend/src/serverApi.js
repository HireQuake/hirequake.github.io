const API_BASE = import.meta.env.VITE_API_BASE || "/api";

async function get(path) {
  const res = await fetch(`${API_BASE}${path}`);
  if (!res.ok) throw new Error(`API error: ${res.status}`);
  return res.json();
}

// Used as the href of a download link, so the browser saves the file itself.
export function buildExportUrl({ days, minConfidence }) {
  const params = new URLSearchParams({ days: String(days), limit: "400000" }) /* MAP_MAX in events.py; without it only 20,000 come */;
  if (minConfidence) params.set("min_confidence", minConfidence);
  return `${API_BASE}/events/export?${params}`;
}

export const fetchMap = () => get("/map"); // see decode() in dataset.js
export const fetchOverview = () => get("/overview"); // the first picture, and whether the map is new
export const fetchLinks = () => get("/links"); // addresses of the ads, {id: url}
export const fetchSearchPages = () => get("/search-pages");
export const fetchDelta = (days) => get(`/delta?days=${days}`); // where hiring grows
export const fetchMeta = () => get("/meta");
export const fetchSourceHealth = () => get("/sources"); // which sources stopped working
export const fetchCompanies = () => get("/companies?limit=30000"); // totals and page addresses
export const fetchCompanyTimeline = (name) => get(`/companies/${encodeURIComponent(name)}/timeline?days=90`);
export const fetchTrends = () => get("/trends?days=365&bucket=week");
