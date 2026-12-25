// The language of the interface. English texts are the keys of the
// translation (ru.js), so the code reads as it looks on the screen, and a text
// without a translation is shown in English. No JSX or import.meta here: the
// tests run it in plain Node.
import { FORMS, TEXTS } from "./ru.js";

const KEY = "pulsemap.lang"; // localStorage: chosen by hand

function pick() {
  if (typeof window === "undefined") return "en";
  try {
    const chosen = localStorage.getItem(KEY);
    if (chosen) return chosen === "ru" ? "ru" : "en";
  } catch { /* private window */ }
  return /^ru\b/i.test(navigator.languages?.[0] || navigator.language || "") ? "ru" : "en";
}

export let LANG = pick();
const LOCALE = { en: "en-US", ru: "ru-RU" };

/** For the switch: names of roles and the like are put together once, so the page starts again. */
export function changeLanguage() {
  try { localStorage.setItem(KEY, LANG === "ru" ? "en" : "ru"); } catch { return; }
  window.location.reload();
}
export const setLanguageForTest = (lang) => { LANG = lang; };

/** t("Last {n} days", { n: 5 }) */
export function t(text, values) {
  const said = (LANG === "ru" && TEXTS[text]) || text;
  return values ? said.replace(/\{(\w+)\}/g, (_, name) => values[name]) : said;
}

/** Before the address of a page of the site that is in both languages. */
export const inLanguage = () => (LANG === "ru" ? "ru/" : "");

export const num = (n) => n.toLocaleString(LOCALE[LANG]);
export const dateText = (ms, options) => new Date(ms).toLocaleDateString(LOCALE[LANG], options);

const rules = new Intl.PluralRules("ru");
/** The word alone, for where the number stands by itself. */
export const wordFor = (n, one, many) => plural(n, one, many).slice(num(n).length + 1);

/** "3 open jobs", «3 открытые вакансии» */
export function plural(n, one, many = `${one}s`) {
  const forms = LANG === "ru" && FORMS[one];
  if (forms) return `${num(n)} ${forms[{ one: 0, few: 1 }[rules.select(n)] ?? 2]}`;
  return `${num(n)} ${n === 1 ? one : many}`;
}
