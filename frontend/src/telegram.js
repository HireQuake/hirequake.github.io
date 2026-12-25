// The button that follows the current filters in Telegram. The bot reads the
// same five fields in the same order: from_link in backend/app/telegram_bot.py.

/** t.me link, or null when there is no bot or it could not follow exactly these filters. */
export function followLink(f, bot) {
  const one = [f.skills, f.roles, f.workplaces, f.levels];
  if (!bot || f.withSalary || f.minConfidence || !f.showHiring || one.some((list) => list.length > 1)) return null;
  const text = [...one.map((list) => list[0] || ""), f.country].join("|");
  if (text === "||||" || /[^\x20-\x7e]/.test(text)) return null; // btoa throws on other letters, and an address may hold any
  const payload = btoa(text).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
  return payload.length <= 64 ? `https://t.me/${bot}?start=${payload}` : null; // Telegram's limit
}

/** The same for one company, by the address of its page ("company/acme/"). */
export function followCompany(page, bot) {
  const slug = page?.match(/company\/([a-z0-9-]+)\/$/)?.[1];
  return bot && slug && slug.length <= 62 ? `https://t.me/${bot}?start=c-${slug}` : null;
}

/** The same for the city that a job or a notice stands in. */
export function followCity(e, bot) {
  if (!bot || !e || e.approximate || !/^[A-Z]{2}$/.test(e.country || "")) return null;
  return `https://t.me/${bot}?start=p-${Math.round(e.lat * 1000)}_${Math.round(e.lon * 1000)}_${e.country}`;
}
