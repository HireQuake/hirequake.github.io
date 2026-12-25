import { plural } from "./format.js";
import { num, t } from "./i18n.js";
import EventIcon from "./Icon.jsx";
import { placeName } from "./place.js";

function SavedJobs({ rows, loading, onSelect, onUnsave }) {
  return (
    <>
      <div className="label list-label">{t("Jobs")}</div>
      {rows.map(({ job, event }) => (event || loading ? (
        <button key={job.id} className="row" disabled={!event} onClick={() => onSelect(event, true)}>
          <EventIcon event={event || job} />
          <span className="row-text">
            <span className="row-title">{job.title}</span>
            <span className="row-sub">{[job.company, placeName(event || job)].filter(Boolean).join(" · ")}</span>
          </span>
        </button>
      ) : (
        <div key={job.id} className="row row-gone">
          <EventIcon event={job} />
          <span className="row-text">
            <span className="row-title">{job.title}</span>
            <span className="row-sub">{job.company} · {t("no longer listed")}</span>
          </span>
          <button className="link-btn" onClick={() => onUnsave(job)}>{t("Remove")}</button>
        </div>
      )))}
    </>
  );
}

export default function Watchlist({ rows, onSelect, onSeen, saved, loading, onSelectEvent, onUnsave }) {
  if (!rows.length && !saved.length) {
    return (
      <div className="empty">
        {t("Press Save on a job to keep it here, or Watch on a company to see what changed since your last visit. The list is kept in this browser only.")}
      </div>
    );
  }
  const changed = rows.some((r) => r.hiringDelta || r.layoffsDelta);
  return (
    <div className="list">
      {saved.length > 0 && <SavedJobs rows={saved} loading={loading} onSelect={onSelectEvent} onUnsave={onUnsave} />}
      {rows.length > 0 && <div className="label list-label">{t("Companies")}</div>}
      {changed && <button className="link-btn" onClick={onSeen}>{t("Mark changes as seen")}</button>}
      {rows.map((r) => (
        <button key={r.company} className="row" onClick={() => onSelect(r.company)}>
          <span className="row-text">
            <span className="row-title">{r.company}</span>
            <span className="row-sub">
              {plural(r.hiring, "open job")}
              {r.layoffsDelta > 0 && <span className="negative"> · {plural(r.layoffsDelta, "new layoff")}</span>}
            </span>
          </span>
          {r.hiringDelta !== 0 && (
            <span className={r.hiringDelta > 0 ? "positive" : "negative"}>
              {r.hiringDelta > 0 ? "+" : "−"}{num(Math.abs(r.hiringDelta))}
            </span>
          )}
        </button>
      ))}
    </div>
  );
}
