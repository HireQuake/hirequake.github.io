import { countryName, signed } from "./format.js";
import { inLanguage, LANG, num, t } from "./i18n.js";
import { roleName } from "./roles.js";

const tone = (n) => (n > 0 ? "signal-up" : n < 0 ? "signal-down" : "signal-flat");
const day = (iso) => new Date(`${iso}T00:00:00Z`).toLocaleDateString(LANG === "ru" ? "ru-RU" : "en-US", { day: "numeric", month: "long", timeZone: "UTC" });

/**
 * Where hiring grows and shrinks. While it is open the map is coloured by the
 * same numbers, see addGrowth in mapLayers.js.
 *
 * On a young database every company looks as if it had exploded from zero, so
 * until there is a week of unbroken collection it only says when to come back.
 */
export default function GrowthPanel({ data, days, onDays, onSelectCompany, onSelectCity, onClose }) {
  const row = (key, name, r, onClick) => (
    <button key={key} className="signal-row" onClick={onClick} disabled={!onClick}
      title={t("{opened} opened, {closed} taken down", { opened: num(r.opened), closed: num(r.closed) })}>
      <span className="signal-company">{name}</span>
      <span className="signal-counts">{num(r.then)} → {num(r.now)}</span>
      <span className={`signal-delta ${tone(r.net)}`}>{signed(r.net)}</span>
    </button>
  );
  const list = (title, rows) => rows.length > 0 && <div><div className="label">{title}</div>{rows}</div>;
  const cities = data?.cities || [];
  const best = cities.filter((c) => c.net > 0).sort((a, b) => b.net - a.net).slice(0, 5);
  const worst = cities.filter((c) => c.net < 0).sort((a, b) => a.net - b.net).slice(0, 5);
  const cityRow = (c) => row(`${c.lat},${c.lon}`, `${c.name}, ${countryName(c.country)}`, c, () => onSelectCity(c));
  const companyRow = (c) => row(c.company, c.company, c, () => onSelectCompany(c.company));

  return (
    <div className="panel card">
      <div className="card-top">
        <span className="panel-title">{t("Where hiring grows")}</span>
        <button className="close-btn" onClick={onClose} aria-label={t("Close")}>×</button>
      </div>
      <div className="chips">
        {[7, 30].map((n) => (
          <button key={n} className={`chip ${days === n ? "chip-on" : ""}`} aria-pressed={days === n} onClick={() => onDays(n)}>{t("{n} days", { n })}</button>
        ))}
      </div>
      {!data && <div className="empty">{t("Loading…")}</div>}
      {data && !data.all && (
        <div className="empty">
          {data.ready_from
            ? t("Not known yet. A change is counted only after a week of unbroken collection, so it will be here from {day}.", { day: day(data.ready_from) })
            : t("Not enough history yet.")}
        </div>
      )}
      {data?.all && (
        <div className="growth-body">
          <div className="growth-total">
            <b className={tone(data.all.net)}>{signed(data.all.net)}</b>
            <span>{t("{opened} opened, {closed} taken down", { opened: num(data.all.opened), closed: num(data.all.closed) })}</span>
          </div>
          <p className="note">{t("Jobs since {day}, only at the {n} employers followed all that time. The filters do not apply here.", { day: day(data.since), n: num(data.employers) })}</p>
          <div className="growth-legend">
            <i className="growth-down" />{t("shrinking")}<i className="growth-flat" />{t("little change")}<i className="growth-up" />{t("growing")}
          </div>
          {data.layoffs.notices > 0 && (
            <p className="note">{t("Layoff notices in that time: {n}, people in them: {people}. They are not part of the change.", { n: num(data.layoffs.notices), people: num(data.layoffs.people) })}</p>
          )}
          {list(t("Kinds of work"), data.roles.filter((r) => r.role !== "other").sort((a, b) => b.net - a.net).map((r) => row(r.role, roleName(r.role), r)))}
          {list(t("Cities that grow most"), best.map(cityRow))}
          {list(t("Cities that shrink most"), worst.map(cityRow))}
          {list(t("Employers that grow most"), data.growing.slice(0, 8).map(companyRow))}
          {list(t("Employers that shrink most"), data.shrinking.slice(0, 8).map(companyRow))}
        </div>
      )}
      <p className="note"><a className="link-btn" href={`${inLanguage()}methods/`}>{t("How it is counted")}</a></p>
    </div>
  );
}
