// Filters and map position live in the address, so any view is a link that
// can be shared and survives a refresh.

export const ANY_AGE = 3650;
// Older ads are often standing ones that nobody is hired through. Layoffs are
// shown for the whole year. Keep in step with OLD_DAYS in backend/app/live.py.
export const USUAL_AGE = 180;

export function readUrlState(search) {
  const p = new URLSearchParams(search);
  const num = (key, fallback) => {
    const v = Number(p.get(key));
    return Number.isFinite(v) && p.get(key) ? v : fallback;
  };
  const list = (key) => (p.get(key) || "").split(",").filter(Boolean);
  const lat = num("lat", null);
  const lon = num("lon", null);
  return {
    filters: {
      days: num("days", USUAL_AGE),
      minConfidence: p.get("conf") || "",
      showHiring: p.get("hiring") !== "0",
      showLayoffs: p.get("layoffs") !== "0",
      roles: list("role"),
      levels: list("level"),
      workplaces: list("work"),
      skills: list("skill"),
      withSalary: p.get("pay") === "1",
      noZombies: p.get("fresh") === "1",
      country: p.get("country") || "",
    },
    company: p.get("company") || "",
    event: num("event", null),
    initialView: lat !== null && lon !== null ? { center: [lon, lat], zoom: num("z", 3.4) } : null,
  };
}

export function writeUrlState({ filters: f, viewport, company, event }) {
  const p = new URLSearchParams();
  if (f.days !== USUAL_AGE) p.set("days", f.days);
  if (f.minConfidence) p.set("conf", f.minConfidence);
  if (!f.showHiring) p.set("hiring", "0");
  if (!f.showLayoffs) p.set("layoffs", "0");
  if (f.roles.length) p.set("role", f.roles.join(","));
  if (f.levels.length) p.set("level", f.levels.join(","));
  if (f.workplaces.length) p.set("work", f.workplaces.join(","));
  if (f.skills.length) p.set("skill", f.skills.join(","));
  if (f.withSalary) p.set("pay", "1");
  if (f.noZombies) p.set("fresh", "1");
  if (f.country) p.set("country", f.country);
  if (company) p.set("company", company);
  if (event) p.set("event", event);
  if (viewport) {
    p.set("lat", viewport.center.lat.toFixed(4));
    p.set("lon", viewport.center.lng.toFixed(4));
    p.set("z", viewport.zoom.toFixed(2));
  }
  return `?${p}`;
}
