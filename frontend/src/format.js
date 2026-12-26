// Wording shared by the panels.
import { LANG, num, plural, t } from "./i18n.js";

export { plural };

// API timestamps are UTC without a zone; without the Z a browser reads them
// as local time.
export function utcMs(iso) {
  if (!iso) return NaN;
  return Date.parse(/[Zz]|[+-]\d{2}:?\d{2}$/.test(iso) ? iso : `${iso}Z`);
}

/** "3h ago", or with `bare` just "3h". */
export function ageText(ms, now = Date.now(), bare = false) {
  const secs = Math.floor((now - ms) / 1000);
  if (!Number.isFinite(secs)) return null;
  const ago = (n, unit) => t(bare ? `{n}${unit}` : `{n}${unit} ago`, { n: Math.floor(n) });
  if (secs < 0) return t("just now"); // small clock skew should not read "in -3s"
  if (secs < 60) return ago(secs, "s");
  if (secs < 3600) return ago(secs / 60, "m");
  if (secs < 86400) return ago(secs / 3600, "h");
  return ago(secs / 86400, "d");
}

export const relativeTime = (iso) => (iso ? ageText(utcMs(iso)) : null);

const regions = Object.fromEntries(["en", "ru"].map((lang) => [lang, new Intl.DisplayNames([lang], { type: "region" })]));
export function countryName(code, lang = LANG) {
  try {
    return regions[lang].of(code) || code;
  } catch {
    return code || t("Unknown"); // not an ISO code
  }
}

/** "$120K – $150K / year", or null when the employer published no figure. */
export function salaryText({ salary_min: low, salary_max: high, currency, period }) {
  if (!low || !currency) return null;
  const style = { style: "currency", currency, maximumFractionDigits: 0 };
  if (high >= 10000) Object.assign(style, { notation: "compact", maximumFractionDigits: high < 100000 ? 1 : 0 });
  let format;
  try {
    format = new Intl.NumberFormat("en-US", style);
  } catch {
    return null; // not a currency
  }
  const range = low === high ? format.format(low) : `${format.format(low)} – ${format.format(high)}`;
  return `${range} / ${t(period)}`;
}

const BOARDS = {
  greenhouse: "Greenhouse", lever: "Lever", ashby: "Ashby", workable: "Workable",
  recruitee: "Recruitee", workday: "Workday", personio: "Personio", teamtailor: "Teamtailor",
  bamboohr: "BambooHR", breezy: "Breezy", gupy: "Gupy", oracle: "Oracle Recruiting", eightfold: "Eightfold", hrmos: "HRMOS", herp: "HERP", successfactors: "SuccessFactors",
};
const SOURCES = {
  jobtech_se: t("Platsbanken, Sweden's public job service"), warn_act: t("US WARN notice"), canarywhistle: t("US WARN notice (CanaryWhistle)"),
  mpsv_cz: t("Czech Labour Office"), quebec_notices: t("Quebec collective dismissal notice"),
  eurofound_erm: t("Eurofound restructuring monitor"), gdelt_news: t("News headline (GDELT)"),
  adzuna: t("Adzuna job aggregator"), jobposting_schema: t("Company career page"),
  career_site: t("Company career page"), jobs_ge: "jobs.ge", jobsearch_az: "jobsearch.az",
};
export const sourceText = (name) => (BOARDS[name]
  ? t("{name} job board", { name: BOARDS[name] }) : SOURCES[name] || (name || t("Unknown")).replaceAll("_", " "));

export const signed = (n) => (n > 0 ? `+${num(n)}` : n < 0 ? `−${num(-n)}` : "0");
