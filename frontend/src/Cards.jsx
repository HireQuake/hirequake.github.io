import { useMemo, useState } from "react";
import CompanyTimeline from "./CompanyTimeline.jsx";
import { cityStats, elsewhere, roleStats, uniqueJobs } from "./dataset.js";
import { ageText, plural, salaryText, sourceText } from "./format.js";
import { inLanguage, num, t } from "./i18n.js";
import EventIcon from "./Icon.jsx";
import { fullPlace, groupByCompany, placeName, placesText, spotName } from "./place.js";
import { LEVELS, roleName, WORKPLACES } from "./roles.js";
import { followCity, followCompany } from "./telegram.js";

// What is shown on the right after a click: one event, a company or a place.

const DAY = 86_400_000;
const LONG_OPEN = 90; // days at which the age bar is full
const MAX_ROWS = 200;
const CITIES = 6;

const ageLine = (days) => (days === 0 ? t("posted today")
  : days > LONG_OPEN ? t("open for more than {days}", { days: plural(LONG_OPEN, "day") }) : t("open for {days}", { days: plural(days, "day") }));

function Card({ children, onClose, onBack }) {
  return (
    <section className="panel card">
      <div className="card-top">
        {onBack ? <button className="link-btn" onClick={onBack}>← {t("Back")}</button> : <span />}
        <button className="close-btn" onClick={onClose} aria-label={t("Close")}>×</button>
      </div>
      {children}
    </section>
  );
}

function ShareButton() {
  const [done, setDone] = useState(false);
  const share = async () => {
    try {
      await navigator.clipboard.writeText(window.location.href);
      setDone(true);
      setTimeout(() => setDone(false), 1500);
    } catch {
      window.prompt(t("Copy this link:"), window.location.href); // no clipboard without https
    }
  };
  return <button className="action" onClick={share}>{done ? t("Link copied") : t("Copy link")}</button>;
}

const Counts = ({ jobs, layoffs }) => (
  <div className="card-counts">
    {jobs > 0 && <span className="positive">{plural(jobs, "open job")}</span>}
    {layoffs > 0 && <span className="negative">{plural(layoffs, "layoff")}</span>}
  </div>
);

function EventRows({ events, onSelect, withCompany }) {
  return (
    <div className="list">
      {events.slice(0, MAX_ROWS).map((e) => (
        <button key={e.id} className="row" onClick={() => onSelect(e, true)}>
          <EventIcon event={e} />
          <span className="row-text">
            <span className="row-title">{e.title || (e.kind === "hiring" ? t("Open job") : t("Layoff"))}</span>
            <span className="row-sub">
              {[withCompany && e.company, placesText(e), salaryText(e)].filter(Boolean).join(" · ")}
            </span>
          </span>
          <span className="row-age">{ageText(e.t, undefined, true)}</span>
        </button>
      ))}
      {events.length > MAX_ROWS && <div className="empty">{t("and {n} more", { n: num(events.length - MAX_ROWS) })}</div>}
    </div>
  );
}

export function EventCard({ event: e, url, urlPending, events, companyCount, spot, saved, onSave, onCompany, onPlace, onSelect, onSkill, ...card }) {
  const hiring = e.kind === "hiring";
  const days = Math.max(0, Math.floor((Date.now() - e.t) / DAY));
  const pay = salaryText(e);
  const tags = hiring
    ? [roleName(e.role), e.level !== "mid" && LEVELS[e.level], WORKPLACES[e.workplace]].filter(Boolean)
    : [];
  const others = elsewhere(events, e);
  return (
    <Card {...card}>
      <div className="card-head">
        <EventIcon event={e} />
        <div>
          <button className="card-company" onClick={() => onCompany(e.company)}>{e.company}</button>
          <div className="card-sub">{hiring ? t("is hiring") : t("announced a layoff")}</div>
        </div>
      </div>
      <h2 className="card-title">{e.title}</h2>
      {tags.length > 0 && <div className="tags">{tags.map((t) => <span key={t} className="tag">{t}</span>)}</div>}
      {pay && <div className="pay">{pay}</div>}
      {e.skills.length > 0 && (
        <div className="tags">
          {e.skills.map((s) => (
            <button key={s} className="tag tag-link" title={t("Show only jobs that name {skill}", { skill: s })} onClick={() => onSkill(s)}>{s}</button>
          ))}
        </div>
      )}

      <dl className="facts">
        {e.headcount > 0 && <><dt>{t("People")}</dt><dd>{num(e.headcount)}</dd></>}
        <dt>{t("Place")}</dt>
        <dd>
          {fullPlace(e)}
          {e.approximate && (
            <span className="fact-note">
              {{ country: t("Shown at the centre of the country; the exact town is not known."),
                state: t("Shown at the centre of the state; the exact town is not known.") }[e.precision]
                || t("Shown at the centre of the district; the exact town is not known.")}
            </span>
          )}
        </dd>
        {others.length > 0 && (
          <>
            <dt>{t("Also in")}</dt>
            <dd className="also">
              {others.slice(0, 12).map((o) => (
                <button key={o.id} className="link-btn" onClick={() => onSelect(o, true)}>{placeName(o)}</button>
              ))}
              {others.length > 12 && <span className="row-faint">{t("and {n} more", { n: others.length - 12 })}</span>}
            </dd>
          </>
        )}
        <dt>{hiring ? t("Posted") : t("Date")}</dt>
        <dd>{Number.isFinite(e.t) ? `${new Date(e.t).toISOString().slice(0, 10)}, ${ageText(e.t)}` : t("date unknown")}</dd>
        <dt>{t("Source")}</dt>
        <dd>{sourceText(e.source)} <span className={`conf-pill conf-${e.confidence}`}>{t(e.confidence)}</span></dd>
      </dl>
      {hiring && Number.isFinite(e.t) && (
        <div className="age">
          <span className="age-fill" style={{ width: `${Math.min(100, (days / LONG_OPEN) * 100)}%` }} />
          <span className="age-text">{ageLine(days)}</span>
        </div>
      )}

      {!url && urlPending && <span className="primary primary-wait">{t("Finding the ad…")}</span>}
      {url && (
        <a className="primary" href={url} target="_blank" rel="noreferrer">
          {hiring ? t("Open the job ad") : t("Open the source")}
        </a>
      )}
      <div className="actions">
        {hiring && (
          <button className={`action ${saved ? "action-on" : ""}`} onClick={onSave} aria-pressed={saved}>{saved ? `★ ${t("In saved")}` : `☆ ${t("Save")}`}</button>
        )}
        {companyCount > 1 && <button className="action" onClick={() => onCompany(e.company)}>{t("All {n} at {company}", { n: num(companyCount), company: e.company })}</button>}
        {spot?.events.length > 1 && <button className="action" onClick={() => onPlace(spot)}>{t("All {n} here", { n: num(spot.events.length) })}</button>}
        <ShareButton />
      </div>
    </Card>
  );
}

const rolesText = (roles, most = 3) => roles.slice(0, most).map((r) => `${roleName(r.role)} ${num(r.jobs)}`).join(" · ");

/** What the company looks for in each city. A city opens to its jobs. */
function Cities({ events, onSelect }) {
  const [open, setOpen] = useState(null);
  const [all, setAll] = useState(false);
  const cities = useMemo(() => cityStats(events), [events]);
  if (cities.length < 2) return null;
  return (
    <div className="cities">
      <div className="label">{t("By city")}</div>
      {cities.slice(0, all ? MAX_ROWS : CITIES).map((c) => (
        <div key={c.key}>
          <button className="row" aria-expanded={open === c.key} onClick={() => setOpen(open === c.key ? null : c.key)}>
            <span className="row-text">
              <span className="row-title">{c.name}</span>
              <span className="row-sub">
                {rolesText(c.roles)}
                {c.people > 0 && <span className="negative">{c.jobs > 0 && " · "}{t("laid off: {n}", { n: num(c.people) })}</span>}
              </span>
            </span>
            <span className={c.jobs ? "positive" : "negative"}>{num(c.jobs || c.events.length)}</span>
          </button>
          {open === c.key && <EventRows events={uniqueJobs(c.events)} onSelect={onSelect} />}
        </div>
      ))}
      {!all && cities.length > CITIES && <button className="link-btn" onClick={() => setAll(true)}>{t("All cities: {n}", { n: num(cities.length) })}</button>}
      <div className="label">{t("All events")}</div>
    </div>
  );
}

const BOT = import.meta.env?.VITE_TELEGRAM_BOT;

function Telegram({ href }) {
  return href && <a className="action" href={href} target="_blank" rel="noreferrer" title={t("New jobs and layoffs in Telegram")}>Telegram</a>;
}

export function CompanyCard({ detail, page, inRussian, timeline, watched, onWatch, onSelect, ...card }) {
  return (
    <Card {...card}>
      <div className="card-company">{detail.company}</div>
      <Counts jobs={detail.hiring_count} layoffs={detail.layoff_count} />
      <div className="actions">
        <button className={`action ${watched ? "action-on" : ""}`} onClick={onWatch} aria-pressed={watched}>
          {watched ? `★ ${t("Watching")}` : `☆ ${t("Watch")}`}
        </button>
        {page && <a className="action" href={`${inRussian ? inLanguage() : ""}${page}`}>{t("Page")}</a>}
        {page && <a className="action" href={`${page}feed.xml`}>RSS</a>}
        <Telegram href={followCompany(page, BOT)} />
        <ShareButton />
      </div>
      {timeline?.company === detail.company && <CompanyTimeline series={timeline.series} />}
      {detail.events.length === 0 && <div className="empty">{t("Nothing on the map for this company right now.")}</div>}
      <div className="scroll">
        <Cities key={detail.company} events={detail.events} onSelect={onSelect} />
        <EventRows events={uniqueJobs(detail.events)} onSelect={onSelect} />
      </div>
    </Card>
  );
}

export function PlaceCard({ spot, onSelect, onZoom, ...card }) {
  const [open, setOpen] = useState(null);
  const groups = groupByCompany(spot.events);
  const roles = roleStats(spot.events);
  return (
    <Card {...card}>
      <div className="card-company">{spotName(spot.events)}</div>
      <Counts jobs={spot.jobs} layoffs={spot.layoffs} />
      {roles.length > 1 && <div className="tags">{roles.slice(0, 6).map((r) => <span key={r.role} className="tag">{roleName(r.role)} {num(r.jobs)}</span>)}</div>}
      {!spot.approximate && (
        <div className="actions">
          <button className="action" onClick={onZoom}>{t("Zoom in to the jobs")}</button>
          <Telegram href={followCity(spot.events[0], BOT)} />
        </div>
      )}
      <div className="list">
        {groups.map(({ company, events }) => (
          <div key={company}>
            <button
              className="row"
              aria-expanded={events.length > 1 ? open === company : undefined}
              onClick={() => (events.length === 1 ? onSelect(events[0], true) : setOpen(open === company ? null : company))}
            >
              <span className="row-text">
                <span className="row-title">{company}</span>
                {events.length === 1 && <span className="row-sub">{events[0].title}</span>}
              </span>
              <span className={events[0].kind === "hiring" ? "positive" : "negative"}>{events.length}</span>
            </button>
            {open === company && <EventRows events={events} onSelect={onSelect} />}
          </div>
        ))}
      </div>
    </Card>
  );
}
