import { t } from "./i18n.js";

/**
 * Hiring-velocity panel -- companies expanding or contracting.
 *
 * This is the part of the product that isn't just "a map of jobs", so it
 * gets real estate rather than being buried in the API. It's also the part
 * most able to mislead: on a fresh database every company looks like it
 * exploded from zero. So when the backend reports insufficient history,
 * this renders that state honestly instead of drawing a confident-looking
 * list of meaningless numbers.
 */
export default function SignalsPanel({ data, loading, onSelectCompany, onClose }) {
  const rows = data?.signals || [];

  return (
    <div className="panel card">
      <div className="card-top">
        <span className="panel-title">{t("Hiring velocity")}</span>
        <button className="close-btn" onClick={onClose} aria-label={t("Close")}>×</button>
      </div>

      {loading && <div className="empty">{t("Loading…")}</div>}

      {!loading && data && !data.sufficient_history && (
        <div className="empty">
          {/* The honest state. Showing the numbers anyway would make a
              day-one database look like a market crash. */}
          {t("Not enough history yet.")}
          {data.history_days != null && (
            <> {t("Tracking for {n} d: velocity needs at least two collections a day or more apart.", { n: data.history_days })}</>
          )}
        </div>
      )}

      {!loading && data?.sufficient_history && rows.length === 0 && (
        <div className="empty">{t("No companies moved enough to report.")}</div>
      )}

      {!loading && data?.sufficient_history && rows.length > 0 && (
        <>
          <div className="note">
            {t("open postings, last {n} d", { n: data.effective_window_days ?? data.window_days })}
          </div>
          <div className="list">
            {rows.map((r) => (
              <button
                key={r.company}
                className="signal-row"
                onClick={() => onSelectCompany?.(r.company)}
                title={t("{before} → {after} open postings", { before: r.open_before, after: r.open_now })}
              >
                <span className="signal-company">{r.company}</span>
                <span className="signal-counts">
                  {r.open_before} → {r.open_now}
                </span>
                <span
                  className={
                    r.direction === "expanding"
                      ? "signal-delta signal-up"
                      : r.direction === "contracting"
                      ? "signal-delta signal-down"
                      : "signal-delta signal-flat"
                  }
                >
                  {r.change > 0 ? "+" : ""}
                  {r.change}
                  {/* change_pct is null when the earlier count was zero --
                      there's no percentage from a zero base, and printing
                      "Infinity%" would be worse than printing nothing. */}
                  {r.change_pct != null && ` (${r.change_pct > 0 ? "+" : ""}${r.change_pct}%)`}
                </span>
              </button>
            ))}
          </div>
        </>
      )}
    </div>
  );
}
