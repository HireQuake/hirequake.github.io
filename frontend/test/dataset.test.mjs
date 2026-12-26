/** The rules the browser applies to the downloaded events. */
import assert from "node:assert/strict";
import {
  cityStats, companyDetail, decode, elsewhere, filterEvents, groupSpots, inBounds, pageKey, roleStats, search, searchIndex, skillStats, swarm, timeRange, understand,
  topBy, uniqueJobs, upTo,
} from "../src/dataset.js";
import { ageText, relativeTime, salaryText } from "../src/format.js";
import { placeName } from "../src/place.js";
import { readUrlState, writeUrlState } from "../src/urlState.js";

let passed = 0;
function check(name, fn) {
  fn();
  passed += 1;
  console.log(`PASS: ${name}`);
}

const NOW = Date.parse("2026-12-20T12:00:00Z");
const DAY = 86_400_000;
let id = 0;
const event = (props = {}) => ({
  id: (id += 1), kind: "hiring", company: "Acme", title: "Engineer", city: "Almaty", country: "KZ", lat: 43.2, lon: 76.9,
  confidence: "high", role: "software", level: "mid", workplace: null, salary_min: null, approximate: false, skills: [], job: null, places: 1,
  t: NOW - DAY, ...props,
});
const ANY = readUrlState("").filters;
const count = (events, changes) => filterEvents(events, { ...ANY, ...changes }, NOW).length;

check("the compact form is unpacked, with missing columns as null", () => {
  const [a, b, c] = decode({
    count: 3, shared: { kind: ["hiring", "layoff"] }, places: { city: [null, "Rome"], precision: ["state", "city"] },
    columns: { id: [1, 2, 3], kind: [1, 0, 0], place: [0, 1, 1], date: [-100, null, 40], salary_min: { at: [2], is: [70] }, job: { at: [], is: [] } },
  });
  assert.deepEqual([a.kind, a.t, a.approximate, a.salary_min], ["layoff", 100_000, true, null]);
  assert.equal(b.kind, "hiring");
  assert.ok(Number.isNaN(b.t));
  assert.deepEqual([c.t, c.city, c.approximate, c.salary_min, c.job, c.places], [60_000, "Rome", false, 70, null, 1]);
});

check("the date window includes its edge and leaves out unknown dates", () => {
  assert.equal(count([event({ t: NOW - 7 * DAY }), event({ t: NOW - 7 * DAY - 1 }), event({ t: NaN })], { days: 7 }), 1);
});

check("confidence, country and kind", () => {
  const list = ["high", "medium", "low", "demo"].map((confidence) => event({ confidence }));
  assert.equal(count(list, { minConfidence: "medium" }), 2);
  assert.equal(count(list, {}), 4);
  assert.equal(count([event(), event({ country: "DE" })], { country: "DE" }), 1);
  assert.equal(count([event(), event({ kind: "layoff" })], { showHiring: false }), 1);
});

check("job filters combine and never hide layoffs", () => {
  const list = [event({ role: "ai", workplace: "remote" }), event({ role: "ai" }), event({ kind: "layoff", role: null })];
  assert.equal(count(list, { roles: ["ai"], workplaces: ["remote"] }), 2);
  assert.equal(count(list, { withSalary: true }), 1);
});

check("the visible area works on both sides of the date line", () => {
  const list = [event({ lon: 179 }), event({ lon: -179 }), event({ lon: 0 })];
  assert.equal(inBounds(list, [170, 0, 190, 80]).length, 2);
  assert.equal(inBounds(list, [-190, 0, -170, 80]).length, 2);
});

check("jobs of one city spread out without overlap and stay near it", () => {
  const list = Array.from({ length: 900 }, (_, i) => event({ t: NOW - i * 1000 }));
  const at = [...swarm(groupSpots(list)).values()];
  assert.equal(new Set(at.map(String)).size, 900);
  assert.ok(Math.max(...at.map(([, lat]) => Math.abs(lat - 43.2))) < 0.14);
});

check("thousands of jobs in one city stay near it", () => {
  const list = Array.from({ length: 9000 }, (_, i) => event({ t: NOW - i * 1000 }));
  const at = [...swarm(groupSpots(list)).values()];
  assert.equal(new Set(at.map(String)).size, 9000);
  assert.ok(Math.max(...at.map(([, lat]) => Math.abs(lat - 43.2))) <= 0.2);
});

check("a new job does not move the others", () => {
  const list = Array.from({ length: 20 }, (_, i) => event({ t: NOW - i * 1000 }));
  const before = swarm(groupSpots(list));
  const after = swarm(groupSpots([event({ t: NOW }), ...list]));
  for (const e of list.slice(1)) assert.deepEqual(after.get(e.id), before.get(e.id));
});

check("a job known only to its country gets no position of its own", () => {
  assert.equal(swarm(groupSpots([event({ approximate: true })])).size, 0);
});

check("replay covers the dated events, up to the asked length", () => {
  const list = [event({ t: 1000 }), event({ t: 5000 }), event({ t: NaN })];
  assert.deepEqual(timeRange(list), [1000, 5000]);
  assert.deepEqual(timeRange(list, 3000), [2000, 5000]);
  assert.equal(timeRange([event({ t: 1000 })]), null);
  assert.equal(timeRange([]), null);
  assert.equal(upTo(list, 1000).length, 1);
  assert.equal(upTo(list, 9000).length, 2);
});

check("rankings, and namesake cities kept apart", () => {
  const list = [event({ city: "Paris", country: "FR", lat: 48.9 }), event({ city: "Paris", country: "US", region: "TX", lat: 33.7 }),
    event({ company: "Beta", kind: "layoff" })];
  assert.deepEqual(topBy.companies(list).map((g) => [g.key, g.jobs, g.layoffs]), [["Acme", 2, 0], ["Beta", 0, 1]]);
  assert.deepEqual(topBy.cities(list).map((g) => g.name), ["Almaty, KZ", "Paris, FR", "Paris, TX"]);
});

check("a salary median needs enough ads", () => {
  const paid = (n) => Array.from({ length: n }, () => event({ salary_min: 100, salary_max: 200, currency: "USD", period: "year" }));
  assert.equal(roleStats(paid(19))[0].median, null);
  assert.equal(roleStats(paid(20))[0].median, 150);
});

check("search finds companies, countries, cities and jobs", () => {
  const list = [event(), event({ title: "Senior Rust Engineer", company: "Kaz Labs" })];
  const types = (q) => search(searchIndex(list), list, q).map((x) => x.type);
  assert.deepEqual(types("kaz"), ["company", "country"]);
  assert.deepEqual(types("alma"), ["city"]);
  assert.deepEqual(types("engineer rust"), ["job"]);
  assert.deepEqual(types("k"), []);
});

check("a job in several cities is one job and an icon in each", () => {
  const list = decode({
    count: 3, shared: { skills: ["Go", "SQL"] }, places: { country: ["DE", "FR"], precision: ["city", "city"] },
    columns: {
      id: [1, 2, 3], kind: ["hiring", "hiring", "hiring"], company: ["Acme", "Acme", "Acme"], place: [0, 1, 0],
      skills: [[0, 1], [0, 1], null], job: [0, 0, null],
    },
  });
  assert.deepEqual(list.map((e) => [e.skills, e.places]), [[["Go", "SQL"], 2], [["Go", "SQL"], 2], [[], 1]]);
  assert.deepEqual(uniqueJobs(list).map((e) => e.id), [1, 3]);
  assert.deepEqual(elsewhere(list, list[0]).map((e) => e.id), [2]);
  assert.deepEqual(elsewhere(list, list[2]), []);
  assert.equal(companyDetail(list, "Acme").hiring_count, 2);
  assert.deepEqual(topBy.companies(list).map((g) => g.jobs), [2]);
  assert.deepEqual(topBy.countries(list).map((g) => [g.key, g.jobs]), [["DE", 2], ["FR", 1]]);
  assert.deepEqual(skillStats(list), [{ skill: "Go", jobs: 1 }, { skill: "SQL", jobs: 1 }]);
});

check("an open job without a date is shown unless a shorter period is chosen", () => {
  const usual = readUrlState("").filters;
  const list = [event({ t: NaN }), event({ kind: "layoff", t: NaN })];
  assert.equal(filterEvents(list, usual, NOW).length, 1);
  assert.equal(filterEvents(list, { ...usual, days: 30 }, NOW).length, 0);
});

check("ads older than six months are hidden by default, layoffs are not", () => {
  const usual = readUrlState("").filters;
  const list = [event({ t: NOW - 10 * DAY }), event({ t: NOW - 200 * DAY }), event({ kind: "layoff", t: NOW - 200 * DAY })];
  assert.equal(filterEvents(list, usual, NOW).length, 2);
  assert.equal(filterEvents(list, { ...usual, days: 3650 }, NOW).length, 3);
  assert.equal(filterEvents(list, { ...usual, days: 30 }, NOW).length, 1);
  assert.equal(writeUrlState({ filters: usual }), "?");
});

check("zombie jobs can be hidden: old ads go, unknown dates and layoffs stay", () => {
  const usual = readUrlState("?fresh=1").filters;
  const list = [event({ t: NOW - 80 * DAY }), event({ t: NOW - 100 * DAY }), event({ t: NaN }), event({ kind: "layoff", t: NOW - 100 * DAY })];
  assert.equal(filterEvents(list, usual, NOW).length, 3);
  assert.equal(writeUrlState({ filters: usual }), "?fresh=1");
  assert.equal(pageKey({ ...usual, skills: ["Go"] }), null);
});

check("filters name their page only when it shows the same jobs", () => {
  const usual = readUrlState("").filters;
  assert.equal(pageKey(usual), null);
  assert.equal(pageKey({ ...usual, skills: ["Go"], workplaces: ["remote"], country: "DE", showLayoffs: false }), "Go||remote|DE");
  assert.equal(pageKey({ ...usual, roles: ["data"] }), "|data||");
  for (const other of [{ skills: ["Go", "SQL"] }, { levels: ["junior"], skills: ["Go"] }, { workplaces: ["hybrid"] }]) {
    assert.equal(pageKey({ ...usual, ...other }), null);
  }
});

check("a phrase in the search box becomes filters", () => {
  const list = [
    event({ workplace: "remote", level: "junior", skills: ["Python"], country: "DE", city: "Berlin, Germany" }),
    event({ workplace: "onsite", level: "junior", skills: ["Python"], country: "DE", city: "Berlin, Germany" }),
    event({ workplace: "remote", level: "senior", skills: ["Go"], country: "GB", lat: 51.5, lon: 0, city: "London, UK" })];
  const index = searchIndex(list);
  const first = (q) => search(index, list, q)[0];
  assert.deepEqual(first("remote junior python in Germany").filters,
    { workplaces: ["remote"], levels: ["junior"], skills: ["Python"], country: "DE" });
  assert.equal(first("remote junior python in Germany").jobs, 1);
  assert.equal(first("remote").type, "filters");
  assert.equal(first("remote").jobs, 2);
  assert.equal(first("python").type, "skill"); // alone it is in the list already
  assert.equal(first("remote uk").filters.country, "GB");
  assert.equal(first("remote berlin").jobs, 1);
  assert.equal(first("remote berlin").city.country, "DE");
  assert.equal(understand(index, "remote florist"), null);
});

check("skills narrow the search together and never hide layoffs", () => {
  const list = [event({ skills: ["Go", "SQL"] }), event({ skills: ["Go"] }), event(), event({ kind: "layoff" })];
  assert.equal(count(list, { skills: ["Go"] }), 3);
  assert.equal(count(list, { skills: ["Go", "SQL"] }), 2);
});

check("search by skill, alone and with a city", () => {
  const list = [
    event({ company: "Google", skills: ["JavaScript"] }), event({ skills: ["Go", "Java"], city: "Berlin", country: "DE" }),
    event({ skills: ["Java"], city: "Berlin", country: "DE", job: 7 }), event({ skills: ["Java"], city: "Berlin", country: "DE", job: 7 }),
  ];
  const find = (q) => search(searchIndex(list), list, q);
  assert.deepEqual(find("go").slice(0, 2).map((x) => x.label), ["Go", "Google"]);
  assert.equal(find("java")[0].label, "Java");
  assert.deepEqual(find("java berlin").map((x) => x.type), ["filters", "job", "job"]);
  assert.deepEqual(find("go germany").map((x) => x.type), ["filters", "job"]);
});

check("company detail ignores case and counts both kinds", () => {
  const detail = companyDetail([event(), event({ kind: "layoff" })], "ACME");
  assert.deepEqual([detail.company, detail.hiring_count, detail.layoff_count], ["Acme", 1, 1]);
});

check("a company's jobs and layoffs are summed up by city", () => {
  const munich = { lat: 48.1, lon: 11.6, city: "Munich", country: "DE", precision: "city", approximate: false };
  const list = [event({ ...munich, role: "ai" }), event({ ...munich, role: "ai" }), event({ ...munich, role: "data" }),
    event({ ...munich, kind: "layoff", headcount: 40 }), event({ ...munich, kind: "layoff", headcount: null }),
    event({ ...munich, lat: 51, lon: 10, precision: "country", approximate: true })];
  const cities = cityStats(list);
  assert.equal(cities.length, 1); // the centre of a country is no office
  assert.deepEqual([cities[0].name, cities[0].jobs, cities[0].people], ["Munich, DE", 3, 40]);
  assert.deepEqual(cities[0].roles.map((r) => [r.role, r.jobs]), [["ai", 2], ["data", 1]]);
});

check("the city comes first, also when the board begins with the country", () => {
  assert.equal(placeName({ city: "United States, Washington, Redmond", country: "US" }), "Redmond, Washington, United States");
  assert.equal(placeName({ city: "US, CA, Santa Clara", country: "US" }), "Santa Clara, CA, US");
  assert.equal(placeName({ city: "Berlin, Germany", country: "DE" }), "Berlin, Germany");
  assert.equal(placeName({ city: "Singapore, Singapore", country: "SG" }), "Singapore");
});

check("salaries read as the employer meant them", () => {
  const pay = (salary_min, salary_max, currency, period) => salaryText({ salary_min, salary_max, currency, period });
  assert.equal(pay(222800, 290000, "USD", "year"), "$223K – $290K / year");
  assert.equal(pay(40, 55, "USD", "hour"), "$40 – $55 / hour");
  assert.equal(pay(null, null, null, null), null);
});

check("ages: times without a zone are UTC, small clock skew is not negative", () => {
  const ago = (secs) => new Date(Date.now() - secs * 1000).toISOString().replace("Z", "");
  assert.deepEqual([30, 300, 10800, 172800, -5].map((s) => relativeTime(ago(s))),
    ["30s ago", "5m ago", "3h ago", "2d ago", "just now"]);
  assert.equal(relativeTime(null), null);
  assert.equal(ageText(NaN), null);
});

check("the address restores the same view, and nonsense is ignored", () => {
  const filters = { ...ANY, days: 30, minConfidence: "high", showHiring: false, roles: ["ai", "data"], skills: ["C++", "Node.js"], withSalary: true, country: "KZ" };
  const url = writeUrlState({ filters, viewport: { center: { lat: 48.85, lng: 2.35 }, zoom: 6.5 }, company: "A&B", event: 7 });
  const back = readUrlState(url);
  assert.deepEqual(back, { filters, company: "A&B", event: 7, initialView: { center: [2.35, 48.85], zoom: 6.5 } });
  const bad = readUrlState("?days=abc&lat=xyz&lon=1.0");
  assert.deepEqual([bad.filters.days, bad.initialView], [ANY.days, null]);
  // Links from the layoff pages use these.
  assert.equal(readUrlState("?hiring=0&lat=0&lon=0").initialView.zoom, 3.4);
});

console.log(`\n${passed} check(s) passed`);
