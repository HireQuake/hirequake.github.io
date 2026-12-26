import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import AboutPanel from "./AboutPanel.jsx";
import {
  buildExportUrl, fetchCompanies, fetchCompanyTimeline, fetchLinks, fetchMap, fetchMeta, fetchOverview, fetchDelta, fetchSearchPages, fetchSourceHealth, IS_STATIC,
} from "./api.js";
import { CompanyCard, EventCard, PlaceCard } from "./Cards.jsx";
import {
  activeFilters, companyDetail, decode, earlySpots, filterEvents, groupSpots, inBounds, pageKey, searchIndex, swarm, timeRange, uniqueJobs, upTo,
} from "./dataset.js";
import CountUp from "./CountUp.jsx";
import Dock from "./Dock.jsx";
import FilterPanel from "./FilterPanel.jsx";
import { countryName, plural } from "./format.js";
import { dotClass, healthLabel, healthTitle } from "./health.js";
import { changeLanguage, inLanguage, LANG, t, wordFor } from "./i18n.js";
import GrowthPanel from "./GrowthPanel.jsx";
import { Glyph } from "./Icon.jsx";
import MapView from "./MapView.jsx";
import { nearestSpot } from "./place.js";
import { followLink } from "./telegram.js";
import { LEVELS, roleName, WORKPLACES } from "./roles.js";
import SearchBox from "./SearchBox.jsx";
import StatsPanel from "./StatsPanel.jsx";
import TimeScrubber from "./TimeScrubber.jsx";
import { ANY_AGE, readUrlState, USUAL_AGE, writeUrlState } from "./urlState.js";
import { arrivedSince, loadSaved, previousVisit, savedRows, storeSaved, toggleSaved } from "./visits.js";
import { changesSince, loadWatchlist, markSeen, renewed, saveWatchlist, toggleWatch } from "./watchlist.js";
import "./styles.css";

const INITIAL = readUrlState(window.location.search);
const NO_FILTERS = readUrlState("").filters;
const LAST_VISIT = previousVisit(Date.now());
const MAX_ARRIVALS = 24;
const REFRESH_MS = 5 * 60_000;
const PING_MS = 3500;
const REPLAY_SPAN = 365 * 86_400_000;
const CALM = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

document.documentElement.lang = LANG;
document.title = t("Hire Quake: live map of tech jobs and layoffs");

const TOOLS = {
  list: "M4 6h16M4 12h16M4 18h10",
  filters: "M4 6h16M7 12h10M10 18h4",
  replay: "M7 5l12 7-12 7z",
  stats: "M5 20v-7M12 20V4M19 20v-11",
  columns: "M5 20v-8h4v8M10 20V5h4v15M15 20v-11h4v11M3 20h18",
  growth: "M3 17l6-6 4 4 8-9M15 6h6v6",
  layoffs: "M12 4v14M6 12l6 6 6-6",
  csv: "M12 4v11M7 11l5 5 5-5M5 20h14",
  about: "M12 11v6M12 7v.01M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18z",
};

function Clock() {
  const [now, setNow] = useState(() => new Date());
  useEffect(() => {
    const timer = setInterval(() => setNow(new Date()), 1000);
    return () => clearInterval(timer);
  }, []);
  return <span className="clock">{now.toISOString().slice(11, 16)} <small>UTC</small></span>;
}

export default function App() {
  const [{ events, loadedAt }, setData] = useState({ events: [], loadedAt: 0 });
  const [early, setEarly] = useState(null); // the first picture, until the whole map is here
  const [error, setError] = useState(null);
  const [filters, setFilters] = useState(INITIAL.filters);
  const [viewport, setViewport] = useState(null);
  const [meta, setMeta] = useState(null);
  const [health, setHealth] = useState(null);
  const [companies, setCompanies] = useState([]);
  const [watched, setWatched] = useState(loadWatchlist);
  const [saved, setSaved] = useState(loadSaved);
  const [arrivals, setArrivals] = useState([]);
  const [newsSeen, setNewsSeen] = useState(false);

  // The list covers half of a phone, so there it opens on request.
  const [dock, setDock] = useState(window.innerWidth > 760 ? "live" : null);
  const [panel, setPanel] = useState(null); // filters | stats | growth | about
  const [trail, setTrail] = useState([]);   // opened cards, the last one is shown
  const [focus, setFocus] = useState(null);
  const [hovered, setHovered] = useState(null);
  const [pingIndex, setPingIndex] = useState(0);
  const [growthDays, setGrowthDays] = useState(30);
  const [growth, setGrowth] = useState({}); // days -> answer
  const [timeline, setTimeline] = useState(null);
  const [links, setLinks] = useState({ byId: {}, at: null }); // at: the download of the map they belong to
  const [scrubT, setScrubT] = useState(null); // null is live, a number the moment being replayed
  const [playing, setPlaying] = useState(false);
  const [columns, setColumns] = useState(false);

  useEffect(() => {
    let shown = null;
    const load = () => fetchOverview()
      .then((overview) => {
        setError(null);
        if (overview.generated_at === shown) return undefined; // nothing new, 6 MB saved
        if (!shown) setEarly({ ...overview, spots: earlySpots(overview), newest: decode(overview.newest) });
        return fetchMap().then((payload) => {
          setData({ events: decode(payload), loadedAt: Date.now() });
          setEarly(null);
          shown = payload.generated_at;
        });
      })
      .catch((e) => setError(e.message))
      .then(() => {
        fetchMeta().then(setMeta).catch(() => {});
        fetchSourceHealth().then(setHealth).catch(() => {});
        fetchCompanies().then(setCompanies).catch(() => {});
      });
    load();
    const timer = setInterval(() => { if (!document.hidden) load(); }, REFRESH_MS);
    return () => clearInterval(timer);
  }, []);

  // New jobs light up: those that came with the last refresh, and on the first
  // load those posted since the previous visit.
  const before = useRef([]);
  const fresh = useMemo(
    () => (LAST_VISIT ? uniqueJobs(events.filter((e) => e.kind === "hiring" && e.t > LAST_VISIT && e.t <= loadedAt)) : []),
    [events, loadedAt]);
  useEffect(() => {
    if (!events.length) return;
    const arrived = before.current.length ? uniqueJobs(arrivedSince(before.current, events)) : fresh;
    before.current = events;
    if (!CALM) setArrivals(arrived.slice(0, MAX_ARRIVALS));
  }, [events]);

  const [following, setFollowing] = useState({}); // filters -> address of their page and feed
  // A replay of the year needs the whole year.
  const wholeYear = scrubT !== null && filters.days === USUAL_AGE;
  const filtered = useMemo(
    () => filterEvents(events, wholeYear ? { ...filters, days: ANY_AGE } : filters), [events, filters, wholeYear]);
  const range = useMemo(() => timeRange(upTo(filtered, loadedAt), REPLAY_SPAN), [filtered, loadedAt]);
  const replaying = scrubT !== null && range !== null;
  const visible = useMemo(() => (replaying ? upTo(filtered, scrubT) : filtered), [filtered, replaying, scrubT]);
  // While a company is open, the map shows only that company.
  const card = trail.at(-1);
  const only = trail.findLast((c) => c.type !== "event")?.name;
  const drawn = useMemo(() => (only ? companyDetail(visible, only).events : visible), [visible, only]);
  // The first picture is of everything, so it does not suit a link with filters or to a company.
  const first = early && !INITIAL.company && !activeFilters(filters, USUAL_AGE) ? early : null;
  const spots = useMemo(() => (first ? first.spots : groupSpots(drawn)), [first, drawn]);
  const positions = useMemo(() => swarm(spots), [spots]);
  const inView = useMemo(() => inBounds(visible, viewport?.bbox, viewport?.horizon), [visible, viewport]);
  const drawnInView = useMemo(() => (only ? inBounds(drawn, viewport?.bbox, viewport?.horizon) : inView), [only, drawn, viewport, inView]);
  const feed = useMemo(() => (first ? first.newest : uniqueJobs(upTo(inView, loadedAt)).slice(0, 60)), [first, inView, loadedAt]);
  // Takes a second, so only when somebody searches.
  const index = useMemo(() => { let made; return () => (made ||= searchIndex(events)); }, [events]);
  const totals = useMemo(() => {
    const layoffs = drawnInView.filter((e) => e.kind === "layoff").length;
    return { jobs: uniqueJobs(drawnInView).length - layoffs, layoffs, countries: new Set(drawnInView.map((e) => e.country)).size };
  }, [drawnInView]);
  const watchRows = useMemo(() => changesSince(watched, companies), [watched, companies]);
  // Counts kept by an older version were of ads, not of jobs.
  useEffect(() => {
    const next = renewed(watched, companies);
    if (next !== watched) updateWatched(next);
  }, [watched, companies]);
  const savedList = useMemo(() => savedRows(saved, events), [saved, events]);
  const demo = events.length > 0 && events[0].confidence === "demo";

  // --- cards ---------------------------------------------------------------

  const open = useCallback((card) => {
    setTrail((cards) => [...cards, card]);
    // A phone has room for one panel at a time.
    if (window.innerWidth <= 760) { setDock(null); setPanel(null); }
  }, []);
  const fly = (list, zoom, card = false) => setFocus({ points: list.map((e) => [e.lon, e.lat]), zoom, card });

  const selectEvent = useCallback((event, zoomIn = false) => {
    open({ type: "event", event });
    if (zoomIn) {
      setFocus({ points: [positions.get(event.id) || [event.lon, event.lat]], zoom: event.approximate ? 5 : 10.5, card: true });
    }
  }, [open, positions]);
  const selectPlace = useCallback((spot) => open({ type: "place", lat: spot.lat, lon: spot.lon }), [open]);
  const selectCompany = (name) => {
    open({ type: "company", name });
    fly(companyDetail(events, name).events, 9, true);
  };
  const selectCountry = (code) => {
    setFilters((f) => ({ ...f, country: code }));
    fly(events.filter((e) => e.country === code), 6);
  };
  const addSkill = (skill) => setFilters((f) => ({ ...f, skills: f.skills.includes(skill) ? f.skills : [...f.skills, skill] }));
  const selectCity = (_, sample) => {
    selectPlace(sample);
    fly([sample], 9.5, true);
  };

  const detail = useMemo(
    () => (card?.type === "company" ? companyDetail(events, card.name) : null), [card, events]);
  // Looked up again, so that the card follows the filters and the replay.
  const spotAt = (at) => spots.find((s) => s.lat === at.lat && s.lon === at.lon);
  const spot = card && card.type !== "company" ? spotAt(card.type === "event" ? card.event : card) : null;

  useEffect(() => {
    setTimeline(null);
    if (!detail) return;
    let current = true;
    fetchCompanyTimeline(detail.company).then((data) => current && setTimeline(data)).catch(() => {});
    return () => { current = false; };
  }, [detail?.company]);

  // The addresses of the ads are a large file, downloaded when the first card
  // is opened, and again when an ad is newer than the file.
  const opened = card?.type === "event" ? card.event.id : null;
  useEffect(() => {
    if (opened === null || links.at === loadedAt || links.byId[opened]) return;
    fetchLinks().then((byId) => setLinks({ byId, at: loadedAt })).catch(() => setLinks((l) => ({ ...l, at: loadedAt })));
  }, [opened, loadedAt, links]);

  // A link to a company or an event opens it as soon as the data is here.
  const loaded = events.length > 0;
  useEffect(() => {
    if (!loaded) return;
    const linked = events.find((e) => e.id === INITIAL.event);
    if (linked) selectEvent(linked, !INITIAL.initialView);
    else if (INITIAL.company) selectCompany(INITIAL.company);
  }, [loaded]);

  // --- the ring that walks through the latest events -------------------------

  const pinging = dock === "live" && !card && !replaying && !CALM && panel !== "growth";
  useEffect(() => {
    if (!pinging) return undefined;
    const timer = setInterval(() => setPingIndex((i) => i + 1), PING_MS);
    return () => clearInterval(timer);
  }, [pinging]);
  const ping = hovered || (pinging && feed.length ? feed[pingIndex % Math.min(feed.length, 12)] : null);

  useEffect(() => {
    if (!viewport) return;
    const own = {
      company: card?.type === "company" ? card.name : null, event: card?.type === "event" ? card.event.id : null,
    };
    // Not before the first download, which still needs the old address.
    if (!loaded) return;
    window.history.replaceState(null, "", writeUrlState({ filters, viewport, ...own }));
  }, [filters, viewport, card, loaded]);

  useEffect(() => {
    if (panel !== "growth" || growth[growthDays]) return;
    fetchDelta(growthDays).then((data) => setGrowth((g) => ({ ...g, [growthDays]: data }))).catch((e) => setError(e.message));
  }, [panel, growth, growthDays]);
  const growthShown = panel === "growth" && !card && growth[growthDays]?.all ? growth[growthDays].cities : null;

  const toggleSave = (event) => setSaved((jobs) => {
    const next = toggleSaved(jobs, event, links.byId[event.id]);
    storeSaved(next);
    return next;
  });
  const updateWatched = (next) => { setWatched(next); saveWatchlist(next); };
  const stopReplay = useCallback(() => { setPlaying(false); setScrubT(null); }, []);
  const togglePanel = (name) => {
    const covered = card && name !== "filters";
    setPanel(panel === name && !covered ? null : name);
    if (covered) setTrail([]);
    if (window.innerWidth <= 760) { setDock(null); setTrail([]); }
  };
  const toggleDock = () => {
    setDock(dock ? null : "live");
    if (window.innerWidth <= 760) { setPanel(null); setTrail([]); }
  };

  const wanted = pageKey(filters);
  useEffect(() => {
    if (wanted && !Object.keys(following).length) fetchSearchPages().then(setFollowing).catch(() => {});
  }, [wanted]);
  const bot = followLink(filters, import.meta.env.VITE_TELEGRAM_BOT);
  const page = wanted && ((LANG === "ru" && following[`ru:${wanted}`]) || following[wanted]);
  const chosen = [["workplaces", (v) => WORKPLACES[v]], ["levels", (v) => LEVELS[v]], ["roles", roleName], ["skills", (v) => v]]
    .flatMap(([key, name]) => filters[key].map((value) => ({ key, value, name: name(value) || value })));
  const active = activeFilters(filters, USUAL_AGE);
  const tool = (id, label, onClick, on, extra) => (
    <button className={`tool ${on ? "tool-on" : ""}`} aria-pressed={Boolean(on)} onClick={onClick} {...extra}>
      <Glyph path={TOOLS[id]} />
      {label}
      {id === "filters" && active > 0 && <span className="tool-count">{active}</span>}
    </button>
  );
  const cardProps = {
    onClose: () => setTrail([]),
    onBack: trail.length > 1 ? () => setTrail((cards) => cards.slice(0, -1)) : null,
  };

  return (
    <div className="app">
      <MapView
        events={drawn}
        spots={spots}
        positions={positions}
        now={replaying ? scrubT : loadedAt}
        focus={focus}
        selected={card?.type === "event" ? card.event : null}
        ping={ping}
        arrivals={arrivals}
        replaying={replaying}
        columns={columns}
        growth={growthShown}
        initialView={INITIAL.initialView}
        onSelectEvent={selectEvent}
        onSelectPlace={selectPlace}
        onViewportChange={setViewport}
      />

      <header className="topbar">
        <span className="brand"><i className="brand-mark" />Hire Quake</span>
        <SearchBox
          index={index}
          events={events}
          onPick={(item) => {
            if (item.type === "company") selectCompany(item.key);
            else if (item.type === "filters") {
              setTrail([]);
              setFilters({ ...NO_FILTERS, ...item.filters, showLayoffs: false }); // a wish for a job
              if (item.city) fly([item.city], 9.5);
              else if (item.filters.country) selectCountry(item.filters.country);
            } else if (item.type === "skill") addSkill(item.key);
            else if (item.type === "country") selectCountry(item.key);
            else if (item.type === "job") selectEvent(item.event, true);
            else selectCity(item.key, item.sample);
          }}
        />
        <div className="totals" aria-live="polite">
          <span><b className="positive">{loaded || !first ? <CountUp value={totals.jobs} calm={CALM || replaying} /> : "…"}</b> {wordFor(totals.jobs, "job")}</span>
          <span><b className="negative">{loaded || !first ? <CountUp value={totals.layoffs} calm={CALM || replaying} /> : "…"}</b> {wordFor(totals.layoffs, "layoff")}</span>
          {(loaded || !first) && <span className="totals-extra">{t("{n} on screen", { n: plural(totals.countries, "country", "countries") })}</span>}
        </div>
        {meta && (
          <span className="freshness" title={healthTitle(health)}>
            <i className={`freshness-dot ${dotClass(health, meta)}`} />
            <span className="freshness-text">{healthLabel(health, meta)}</span>
          </span>
        )}
        <Clock />
        <button className="link-btn lang" onClick={changeLanguage} title={t("По-русски")}>{LANG === "ru" ? "EN" : "RU"}</button>
      </header>

      {(error || demo || filters.since || (fresh.length > 0 && !newsSeen) || filters.country || chosen.length > 0 || !filters.showLayoffs) && (
        <div className="notices">
          {error && <div className="notice notice-red">{t("Could not load the data: {error}", { error })}{IS_STATIC ? "" : t(". Is the server running?")}</div>}
          {demo && <div className="notice">{t("Sample data. Real jobs appear after the first collection.")}</div>}
          {fresh.length > 0 && !newsSeen && !filters.since && (
            <span className="notice notice-news">
              <button className="notice-main" onClick={() => setFilters((f) => ({ ...f, since: LAST_VISIT, showLayoffs: false }))}>
                {t("{n} since your last visit", { n: plural(fresh.length, "new job") })}
              </button>
              <button className="notice-close" aria-label={t("Dismiss")} onClick={() => setNewsSeen(true)}>×</button>
            </span>
          )}
          {filters.since && (
            <button className="notice" onClick={() => { setNewsSeen(true); setFilters((f) => ({ ...f, since: null, showLayoffs: true })); }}>
              {t("Only jobs since your last visit")} ×
            </button>
          )}
          {filters.country && (
            <button className="notice" onClick={() => setFilters((f) => ({ ...f, country: "" }))}>
              {t("Only {country}", { country: countryName(filters.country) })} ×
            </button>
          )}
          {!filters.showLayoffs && !filters.since && (
            <button className="notice" onClick={() => setFilters((f) => ({ ...f, showLayoffs: true }))}>{t("Layoffs hidden")} ×</button>
          )}
          {chosen.map(({ key, value, name }) => (
            <button key={key + value} className="notice" onClick={() => setFilters((f) => ({ ...f, [key]: f[key].filter((v) => v !== value) }))}>
              {name} ×
            </button>
          ))}
          {bot && <a className="notice notice-link" href={bot} target="_blank" rel="noreferrer">{t("New ones in Telegram")}</a>}
          {page && <a className="notice notice-link" href={page} title={t("All of these jobs on one page, with an RSS feed of new ones")}>{t("List & RSS")}</a>}
        </div>
      )}

      {dock && (
        <Dock
          tab={dock}
          onTab={setDock}
          inView={inView}
          now={replaying ? scrubT : Date.now()}
          feed={feed}
          pingId={ping?.id}
          loading={!loaded && !first && !error}
          known={loaded}
          onSelectEvent={selectEvent}
          onHoverEvent={setHovered}
          onSelectCompany={selectCompany}
          onSelectCity={selectCity}
          onSelectCountry={selectCountry}
          watchRows={watchRows}
          savedRows={savedList}
          onUnsave={toggleSave}
          onSeen={() => updateWatched(markSeen(watched, companies))}
        />
      )}

      <div className="rail">
        {/* One at a time: next to a card they shrank to a line. They are back when it is closed. */}
        {panel === "stats" && !card && (
          <StatsPanel inView={drawnInView} onClose={() => setPanel(null)} onRole={(role) => setFilters((f) => ({ ...f, roles: [role] }))} onSkill={addSkill} />
        )}
        {panel === "growth" && !card && (
          <GrowthPanel
            data={growth[growthDays]}
            days={growthDays}
            onDays={setGrowthDays}
            onClose={() => setPanel(null)}
            onSelectCompany={selectCompany}
            onSelectCity={(city) => {
              const spot = nearestSpot(spots, city);
              if (spot) selectPlace(spot);
              fly([city], 9.5, true);
            }}
          />
        )}
        {card?.type === "event" && (
          <EventCard
            key={card.event.id}
            event={card.event}
            url={links.byId[card.event.id]}
            urlPending={links.at !== loadedAt}
            events={events}
            companyCount={uniqueJobs(companyDetail(events, card.event.company).events).length}
            onSelect={selectEvent}
            onSkill={addSkill}
            saved={saved.some((j) => j.id === card.event.id)}
            onSave={() => toggleSave(card.event)}
            spot={spot}
            onCompany={selectCompany}
            onPlace={selectPlace}
            {...cardProps}
          />
        )}
        {card?.type === "company" && (
          <CompanyCard
            detail={detail}
            page={companies.find((c) => c.company === detail.company)?.page}
            inRussian={companies.find((c) => c.company === detail.company)?.in_russian}
            timeline={timeline}
            watched={Boolean(watched[detail.company])}
            onWatch={() => updateWatched(toggleWatch(watched, companies.find((c) => c.company === detail.company) || detail))}
            onSelect={selectEvent}
            {...cardProps}
          />
        )}
        {card?.type === "place" && spot && (
          <PlaceCard spot={spot} onSelect={selectEvent} onZoom={() => fly([spot], 10.5, true)} {...cardProps} />
        )}
      </div>

      <div className="bottom">
        {panel === "filters" && (
          <FilterPanel
            events={events}
            filters={filters}
            onChange={(change) => setFilters((f) => ({ ...f, ...change }))}
            onReset={() => setFilters(NO_FILTERS)}
            onClose={() => setPanel(null)}
          />
        )}
        {replaying && (
          <TimeScrubber
            range={range}
            value={scrubT}
            onChange={setScrubT}
            playing={playing}
            onTogglePlay={() => setPlaying((v) => !v)}
            onExit={stopReplay}
            counts={{ hiring: totals.jobs, layoff: totals.layoffs }}
          />
        )}
        <nav className="toolbar" aria-label={t("Tools")}>
          {tool("list", t("List"), toggleDock, dock)}
          {tool("filters", t("Filters"), () => togglePanel("filters"), panel === "filters")}
          {tool("replay", t("Replay"), () => {
            if (replaying) return stopReplay();
            setScrubT(range[0]);
            setPlaying(true);
            return undefined;
          }, replaying, { disabled: !range })}
          {tool("columns", t("3D"), () => setColumns((on) => !on), columns)}
          {tool("stats", t("Stats"), () => togglePanel("stats"), panel === "stats" && !card)}
          {tool("growth", t("Growth"), () => togglePanel("growth"), panel === "growth" && !card)}
          <a className="tool tool-wide" href={`${inLanguage()}layoffs/`}><Glyph path={TOOLS.layoffs} />{t("Layoffs")}</a>
          <a
            className="tool tool-wide"
            href={buildExportUrl(filters)}
            download
            title={IS_STATIC ? t("Every current event, whatever the filters") : t("Everything within the date and confidence filters")}
          >
            <Glyph path={TOOLS.csv} />CSV
          </a>
          {tool("about", t("About"), () => setPanel("about"), panel === "about")}
        </nav>
      </div>

      {panel === "about" && <AboutPanel onClose={() => setPanel(null)} />}
    </div>
  );
}
