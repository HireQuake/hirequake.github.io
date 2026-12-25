import { useState } from "react";
import { topBy } from "./dataset.js";
import { ageText, countryName } from "./format.js";
import { num, t } from "./i18n.js";
import EventIcon from "./Icon.jsx";
import { placesText } from "./place.js";
import Watchlist from "./Watchlist.jsx";

const TABS = { live: t("Latest"), top: t("Top"), watch: t("Saved") };
const TOP = { companies: t("Companies"), cities: t("Cities"), countries: t("Countries") };

/** The list next to the map. It always describes what the map shows. */
export default function Dock({
  tab, onTab, inView, now, feed, pingId, loading, known, onSelectEvent, onHoverEvent, onSelectCompany, onSelectCity, onSelectCountry,
  watchRows, onSeen, savedRows, onUnsave,
}) {
  const [by, setBy] = useState("companies");
  const pick = { companies: onSelectCompany, cities: onSelectCity, countries: onSelectCountry }[by];
  const top = tab === "top" ? topBy[by](inView).slice(0, 40) : [];
  const most = top.length ? top[0].jobs + top[0].layoffs : 1;

  return (
    <section className="panel dock" aria-label={t("Lists")}>
      <div className="tabs" role="tablist">
        {Object.entries(TABS).map(([id, name]) => (
          <button key={id} role="tab" aria-selected={tab === id} className={`tab ${tab === id ? "tab-on" : ""}`} onClick={() => onTab(id)}>
            {name}
            {id === "watch" && watchRows.length + savedRows.length > 0 && <span className="tab-count">{watchRows.length + savedRows.length}</span>}
          </button>
        ))}
      </div>

      {tab === "live" && (
        <div className="list" onMouseLeave={() => onHoverEvent(null)}>
          {feed.map((e) => (
            <button
              key={e.id}
              className={`row ${e.id === pingId ? "row-on" : ""}`}
              onMouseEnter={() => onHoverEvent(e)}
              onClick={() => onSelectEvent(e, true)}
            >
              <EventIcon event={e} />
              <span className="row-text">
                <span className="row-title">{e.company}</span>
                <span className="row-sub">{e.title}</span>
                <span className="row-sub row-faint">{placesText(e)}</span>
              </span>
              <span className="row-age">{ageText(e.t, now, true)}</span>
            </button>
          ))}
        </div>
      )}

      {tab === "top" && (
        <>
          <div className="segments">
            {Object.entries(TOP).map(([id, name]) => (
              <button key={id} className={`segment ${by === id ? "segment-on" : ""}`} aria-pressed={by === id} onClick={() => setBy(id)}>{name}</button>
            ))}
          </div>
          <div className="list">
            {top.map((g, i) => (
              <button key={g.key} className="row row-top" onClick={() => pick(g.key, g.sample)}>
                <span className="row-rank">{i + 1}</span>
                <span className="row-text">
                  <span className="row-title">{by === "countries" ? countryName(g.key) : g.name || g.key}</span>
                  <span className="bar" style={{ width: `${((g.jobs + g.layoffs) / most) * 100}%` }}>
                    <span className="bar-green" style={{ flexGrow: g.jobs }} />
                    <span className="bar-red" style={{ flexGrow: g.layoffs }} />
                  </span>
                </span>
                <span className="row-count">
                  {g.jobs > 0 && <b>{num(g.jobs)}</b>}
                  {g.layoffs > 0 && <i>{num(g.layoffs)}</i>}
                </span>
              </button>
            ))}
          </div>
        </>
      )}

      {tab === "watch" && (
        <Watchlist
          rows={watchRows} onSelect={onSelectCompany} onSeen={onSeen}
          saved={savedRows} loading={!known} onSelectEvent={onSelectEvent} onUnsave={onUnsave}
        />
      )}

      {tab !== "watch" && inView.length === 0 && !(tab === "live" && feed.length > 0) && (
        <div className="empty">{loading ? t("Loading the jobs…") : t("Nothing here with these filters. Zoom out or clear them.")}</div>
      )}
    </section>
  );
}
