// Run: node test/telegram.test.mjs
import assert from "node:assert/strict";
import { followCity, followCompany, followLink } from "../src/telegram.js";
import { readUrlState } from "../src/urlState.js";

const usual = readUrlState("").filters;
const link = followLink({ ...usual, skills: ["C++"], workplaces: ["remote"], country: "DE" }, "a_bot");
assert.equal(atob(link.split("start=")[1].replace(/-/g, "+").replace(/_/g, "/")), "C++||remote||DE");
assert.match(link, /^https:\/\/t\.me\/a_bot\?start=[A-Za-z0-9_-]{1,64}$/);
assert.equal(followLink(usual, "a_bot"), null);
assert.equal(followLink({ ...usual, skills: ["Go"] }, undefined), null);
assert.equal(followLink({ ...usual, skills: ["Go", "SQL"] }, "a_bot"), null);
assert.equal(followLink({ ...usual, skills: ["Питон"] }, "a_bot"), null); // from the address; btoa would throw
assert.equal(followCompany("company/acme-1a2b3c/", "a_bot"), "https://t.me/a_bot?start=c-acme-1a2b3c");
assert.equal(followCompany(null, "a_bot"), null);
assert.equal(followCompany("company/acme/", undefined), null);
assert.equal(followCompany(`company/${"a".repeat(63)}/`, "a_bot"), null); // Telegram's limit
assert.equal(followCity({ lat: 52.524, lon: -13.4111, country: "DE" }, "a_bot"), "https://t.me/a_bot?start=p-52524_-13411_DE");
assert.equal(followCity({ lat: 52.5, lon: 13.4, country: "DE", approximate: true }, "a_bot"), null);
console.log("PASS: the link says exactly what is filtered, or is not shown");
