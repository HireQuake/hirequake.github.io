// Run: node test/i18n.test.mjs
import assert from "node:assert/strict";
import { readdirSync, readFileSync } from "node:fs";
import { ageText, countryName } from "../src/format.js";
import { plural, setLanguageForTest, t } from "../src/i18n.js";
import { FORMS, TEXTS } from "../src/ru.js";
import { search, searchIndex, understand } from "../src/dataset.js";

const src = new URL("../src/", import.meta.url);
const files = readdirSync(src).filter((f) => /\.jsx?$/.test(f) && f !== "ru.js" && f !== "i18n.js");
const code = files.map((f) => [f, readFileSync(new URL(f, src), "utf8")]);

const used = new Set();
for (const [, text] of code) {
  for (const m of text.matchAll(/\bt\(\s*"((?:[^"\\]|\\.)+)"/g)) used.add(JSON.parse(`"${m[1]}"`));
}
const missing = [...used].filter((text) => !TEXTS[text]);
assert.deepEqual(missing, []);
for (const [, text] of code) for (const m of text.matchAll(/plural\([^"()]*(?:\([^)]*\))?[^"()]*, "([^"]+)"/g)) assert.ok(FORMS[m[1]], `no forms of "${m[1]}"`);
console.log(`PASS: all ${used.size} texts are translated`);

const holes = (text) => (text.match(/\{\w+\}/g) || []).sort().join();
const said = Object.keys(TEXTS).filter((text) => holes(text) !== holes(TEXTS[text]) && text !== "open for more than {days}");
assert.deepEqual(said, []);
console.log("PASS: a translation has the same places to fill in");

// Words between tags or in a label that no t() went over.
const bare = code.flatMap(([file, text]) => [...text.matchAll(/(?:>|aria-label="|title="|placeholder=")\s*([A-Z][a-z]+[^<>{}"=();]*)(?=<|")/g)]
  .map((m) => `${file}: ${m[1].trim()}`)).filter((x) => !/: (Hire Quake|Telegram)$/.test(x));
assert.deepEqual(bare, []);
console.log("PASS: nothing on the screen is left in English");

setLanguageForTest("ru");
assert.deepEqual([1, 2, 5, 11, 21].map((n) => plural(n, "job")), ["1 вакансия", "2 вакансии", "5 вакансий", "11 вакансий", "21 вакансия"]);
assert.equal(t("Last {n} days", { n: 5 }), "За 5 дн.");
assert.equal(ageText(0, 3 * 3600_000), "3 ч назад");
assert.equal(ageText(0, 3 * 3600_000, true), "3 ч");
assert.equal(countryName("DE"), "Германия");

const job = {
  id: 1, kind: "hiring", company: "Acme", title: "Engineer", city: "Berlin", country: "DE", lat: 1, lon: 1, t: Date.now(), role: "software",
  level: "mid", workplace: "remote", skills: ["Python"], confidence: "high", salary_min: null,
};
for (const lang of ["ru", "en"]) {
  setLanguageForTest(lang);
  const index = searchIndex([job]);
  for (const query of ["удалённо python в германии", "remote python germany", "Удаленно Python Германия"]) {
    assert.deepEqual(understand(index, query)?.filters, { workplaces: ["remote"], skills: ["Python"], country: "DE" }, `${lang}: ${query}`);
  }
  assert.equal(search(index, [job], "герм")[0].key, "DE");
  assert.equal(search(index, [job], "germ")[0].key, "DE");
}
console.log("PASS: the search understands both languages whatever the interface speaks");
