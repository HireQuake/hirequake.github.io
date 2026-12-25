import { useEffect, useMemo, useState } from "react";
import { fetchTrends } from "./api.js";
import { ageStats, roleStats, skillStats, uniqueJobs, workplaceStats } from "./dataset.js";
import { num, t } from "./i18n.js";
import { roleName, WORKPLACES } from "./roles.js";
import TrendChart from "./TrendChart.jsx";

const usd = (n) => `$${Math.round(n / 1000)}K`;

export default function StatsPanel({ inView, onRole, onSkill, onClose }) {
  const [trends, setTrends] = useState(null);
  useEffect(() => {
    fetchTrends().then(setTrends).catch(() => {});
  }, []);

  const roles = useMemo(() => roleStats(inView), [inView]);
  const places = useMemo(() => workplaceStats(inView), [inView]);
  const ages = useMemo(() => ageStats(inView, Date.now()), [inView]);
  const skills = useMemo(() => skillStats(inView).slice(0, 15), [inView]);
  const jobs = roles.reduce((sum, r) => sum + r.jobs, 0);
  const stated = jobs - places.unknown;
  const withPay = uniqueJobs(inView).filter((e) => e.kind === "hiring" && e.salary_min !== null).length;

  return (
    <section className="panel card">
      <div className="card-top">
        <span className="panel-title">{t("Statistics")}</span>
        <button className="close-btn" onClick={onClose} aria-label={t("Close")}>×</button>
      </div>
      <div className="scroll">
        <div className="label">{t("Jobs on the screen, by role")}</div>
        <div className="list">
          {roles.map((r) => (
            <button key={r.role} className="row row-top" onClick={() => onRole(r.role)}>
              <span className="row-text">
                <span className="row-title">{roleName(r.role)}</span>
                <span className="bar" style={{ width: `${(r.jobs / roles[0].jobs) * 100}%` }}><span className="bar-green" /></span>
              </span>
              <span className="row-count">
                <b>{num(r.jobs)}</b>
                <span className="row-faint">{r.median ? usd(r.median) : "—"}</span>
              </span>
            </button>
          ))}
        </div>
        <p className="note">
          {t("The dollar figure is the median of published US yearly salaries, given only for 20 ads or more. {some} of {all} jobs state a salary.",
            { some: num(withPay), all: num(jobs) })}
        </p>

        {skills.length > 0 && (
          <>
            <div className="label">{t("Skills named most")}</div>
            <div className="list">
              {skills.map((s) => (
                <button key={s.skill} className="row row-top" onClick={() => onSkill(s.skill)}>
                  <span className="row-text">
                    <span className="row-title">{s.skill}</span>
                    <span className="bar" style={{ width: `${(s.jobs / skills[0].jobs) * 100}%` }}><span className="bar-green" /></span>
                  </span>
                  <span className="row-count"><b>{num(s.jobs)}</b></span>
                </button>
              ))}
            </div>
          </>
        )}

        {stated > 0 && (
          <>
            <div className="label">{t("Workplace, where stated")}</div>
            <div className="numbers">
              {Object.entries(WORKPLACES).map(([id, name]) => (
                <div key={id} className="number"><b>{Math.round((places[id] / stated) * 100)}%</b><span>{name}</span></div>
              ))}
            </div>
          </>
        )}
        {ages.median !== null && (
          <>
            <div className="label">{t("Time since posting")}</div>
            <div className="numbers">
              <div className="number"><b>{t("{n} d", { n: num(ages.median) })}</b><span>{t("median")}</span></div>
              <div className="number"><b>{num(ages.fresh)}</b><span>{t("last 7 days")}</span></div>
              <div className="number"><b>{num(ages.old)}</b><span>{t("over 90 days")}</span></div>
            </div>
            <p className="note">{t("An old ad is not proof of a fake one: some positions stay open all year.")}</p>
          </>
        )}
        {trends?.series.length > 1 && (
          <>
            <div className="label">{t("New per week, whole world")}</div>
            <TrendChart series={trends.series} />
          </>
        )}
      </div>
    </section>
  );
}
