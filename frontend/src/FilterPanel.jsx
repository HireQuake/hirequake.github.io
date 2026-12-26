import { useMemo, useState } from "react";
import { filterEvents, skillStats, uniqueJobs } from "./dataset.js";
import { countryName } from "./format.js";
import { num, t } from "./i18n.js";
import { Glyph } from "./Icon.jsx";
import { LEVELS, ROLES, WORKPLACES } from "./roles.js";
import { ANY_AGE, USUAL_AGE } from "./urlState.js";

const AGES = { 1: t("Last 24 hours"), 7: t("Last 7 days"), 30: t("Last 30 days"),
  90: t("Last 90 days"), [USUAL_AGE]: t("Last 6 months"), 365: t("Last year"), [ANY_AGE]: t("Any time") };

const TOP_SKILLS = 18;

const toggled = (list, value) => (list.includes(value) ? list.filter((x) => x !== value) : [...list, value]);

export default function FilterPanel({ events, filters: f, onChange, onReset, onClose }) {
  // How many jobs each choice would show, with the other filters applied.
  const counts = useMemo(() => {
    const count = (filters, key) => {
      const totals = {};
      for (const e of uniqueJobs(filterEvents(events, { ...filters, showHiring: true, showLayoffs: false }))) {
        totals[e[key]] = (totals[e[key]] || 0) + 1;
      }
      return totals;
    };
    return {
      roles: count({ ...f, roles: [] }, "role"),
      levels: count({ ...f, levels: [] }, "level"),
      workplaces: count({ ...f, workplaces: [] }, "workplace"),
    };
  }, [events, f]);
  // Skills combine with "and", so the numbers are within the skills already chosen.
  const skills = useMemo(
    () => skillStats(filterEvents(events, { ...f, showHiring: true, showLayoffs: false })), [events, f]);
  const [skillText, setSkillText] = useState("");
  const wanted = skillText.trim().toLowerCase();
  const shownSkills = [
    ...f.skills.map((skill) => skills.find((s) => s.skill === skill) || { skill, jobs: 0 }),
    ...skills.filter((s) => !f.skills.includes(s.skill) && s.skill.toLowerCase().includes(wanted)).slice(0, TOP_SKILLS),
  ];
  const countries = useMemo(
    () => [...new Set(events.map((e) => e.country).filter(Boolean))]
      .map((code) => [code, countryName(code)]).sort((a, b) => a[1].localeCompare(b[1])),
    [events]);

  const group = (title, key, names, icons) => (
    <fieldset className="group">
      <legend className="label">{title}</legend>
      <div className="chips">
        {Object.entries(names).map(([id, name]) => (
          <button
            key={id}
            className={`chip ${f[key].includes(id) ? "chip-on" : ""}`}
            aria-pressed={f[key].includes(id)}
            onClick={() => onChange({ [key]: toggled(f[key], id) })}
          >
            {icons && <Glyph path={ROLES[id].icon} />}
            {name}
            <span className="chip-count">{num(counts[key][id] || 0)}</span>
          </button>
        ))}
      </div>
    </fieldset>
  );

  return (
    <section className="panel filters" aria-label={t("Filters")}>
      <div className="card-top">
        <span className="panel-title">{t("Filters")}</span>
        <span>
          <button className="link-btn" onClick={onReset}>{t("Clear all")}</button>
          <button className="close-btn" onClick={onClose} aria-label={t("Close")}>×</button>
        </span>
      </div>
      <div className="chips">
        <button className={`chip ${f.showHiring ? "chip-green" : ""}`} aria-pressed={f.showHiring} onClick={() => onChange({ showHiring: !f.showHiring })}>
          {t("Open jobs")}
        </button>
        <button className={`chip ${f.showLayoffs ? "chip-red" : ""}`} aria-pressed={f.showLayoffs} onClick={() => onChange({ showLayoffs: !f.showLayoffs })}>
          {t("Layoffs")}
        </button>
        <button className={`chip ${f.withSalary ? "chip-on" : ""}`} aria-pressed={f.withSalary} onClick={() => onChange({ withSalary: !f.withSalary })}>
          {t("Salary published")}
        </button>
        <button className={`chip ${f.noZombies ? "chip-on" : ""}`} aria-pressed={f.noZombies} onClick={() => onChange({ noZombies: !f.noZombies })}
          title={t("Hides jobs advertised for more than 90 days. An old ad is not proof of a fake one.")}>
          {t("Hide zombie jobs")}
        </button>
      </div>
      {group(t("Role"), "roles", Object.fromEntries(Object.entries(ROLES).map(([id, r]) => [id, r.name])), true)}
      <fieldset className="group">
        <legend className="label">{t("Skills named in the ad")}</legend>
        <input
          className="skill-input"
          placeholder={t("Find a skill")}
          aria-label={t("Find a skill")}
          value={skillText}
          onChange={(e) => setSkillText(e.target.value)}
        />
        <div className="chips">
          {shownSkills.map(({ skill, jobs }) => (
            <button
              key={skill}
              className={`chip ${f.skills.includes(skill) ? "chip-on" : ""}`}
              aria-pressed={f.skills.includes(skill)}
              onClick={() => { onChange({ skills: toggled(f.skills, skill) }); setSkillText(""); }}
            >
              {skill}
              <span className="chip-count">{num(jobs)}</span>
            </button>
          ))}
          {shownSkills.length === 0 && <span className="empty">{t("No such skill in these jobs.")}</span>}
        </div>
      </fieldset>
      {group(t("Level"), "levels", LEVELS)}
      {group(t("Workplace"), "workplaces", WORKPLACES)}
      <div className="fields">
        <label className="field">
          <span className="label">{t("Posted")}</span>
          <select value={f.days} onChange={(e) => onChange({ days: Number(e.target.value) })}>
            {!AGES[f.days] && <option value={f.days}>{t("Last {n} days", { n: f.days })}</option>}
            {Object.entries(AGES).map(([days, name]) => <option key={days} value={days}>{name}</option>)}
          </select>
        </label>
        <label className="field">
          <span className="label">{t("Country")}</span>
          <select value={f.country} onChange={(e) => onChange({ country: e.target.value })}>
            <option value="">{t("All")}</option>
            {countries.map(([code, name]) => <option key={code} value={code}>{name}</option>)}
          </select>
        </label>
        <label className="field">
          <span className="label">{t("Confidence")}</span>
          <select value={f.minConfidence} onChange={(e) => onChange({ minConfidence: e.target.value })}>
            <option value="">{t("Any")}</option>
            <option value="medium">{t("Medium and high")}</option>
            <option value="high">{t("High only")}</option>
          </select>
        </label>
      </div>
      <p className="note">
        {t("Role and level are read from the job title, skills from its text: an ad may name one it does not require. Workplace and salary appear only where the employer states them. These filters do not hide layoffs.")}
      </p>
    </section>
  );
}
