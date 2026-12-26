# Architecture

The project has three parts that meet only at the database: **collecting**, **serving**, **showing**. Each can be run, tested and replaced without the others.

```
HireQuake.io/
├── backend/
│   ├── ingestion/        collecting: one module per source, plus what they share
│   ├── app/              serving: the rules for the data, the API, pages, MCP, Telegram
│   │   └── routers/      one file per group of addresses
│   ├── migrations/       database schema (Alembic)
│   ├── tests/            offline tests
│   └── run_ingest.py     runs the collection, once or in a loop
├── frontend/
│   ├── src/              the map (React, MapLibre GL)
│   └── test/
├── docs/                 this file, design notes, the plan for layer 2
├── tools/                build the offline lists of places
├── .github/workflows/    ci.yml: tests; live.yml: collect and publish without a server
├── start.py              everything on one computer, without Docker
├── collector.py          collects in the background, also while the map is closed
└── docker-compose.yml    everything with PostgreSQL
```

## The way of one job ad

```mermaid
sequenceDiagram
    participant W as Job board
    participant F as Reader (ingestion/*_fetcher.py)
    participant R as Rules (app/)
    participant D as Database
    participant V as Map, pages, MCP

    F->>W: ask for the list, at this vendor's pace
    W-->>F: ads
    F->>R: is it a tech job? which company, place, role, skills?
    R-->>F: one event
    F->>D: insert, or refresh last_seen_at
    Note over F,D: Seen before and now gone:<br/>closed_at is set, but only if the board answered
    V->>D: what is open now?
    D-->>V: open jobs and recent layoffs
```

## Collecting: `backend/ingestion`

| Module | Task |
|---|---|
| `boards.py`, `boards.csv` | which job boards exist, and how fast each vendor may be read |
| `discover_boards.py` | finds new boards in the open Common Crawl index |
| `ats_fetcher.py`, `greenhouse_fetcher.py`, `workday_fetcher.py`, `enterprise_fetcher.py`, `successfactors_fetcher.py`, `japan_fetcher.py` | job board systems |
| `jobtech_fetcher.py`, `czech_fetcher.py`, `cis_fetcher.py` | Sweden, the Czech Republic, former Soviet countries |
| `warn_*.py`, `quebec_fetcher.py`, `erm_fetcher.py` | layoffs: US states, Quebec, Europe |
| `tech_roles.py` | what counts as a tech job |
| `upsert.py` | inserts new events, refreshes known ones |
| `close_stale.py` | closes ads that disappeared, unless the source looks broken |
| `backoff.py`, `run_tracker.py` | waiting after failures; a record of every run |
| `one_at_a_time.py` | keeps two collections from writing to one database |
| `apply_rules.py` | applies improved rules to what is already stored |

## The rules: `backend/app`

| Module | Decides |
|---|---|
| `canonical.py` | that "Google LLC" and "Google" are one company |
| `places.py`, `us_places.py` | where a text such as "Remote, Bavaria" is, without asking a service |
| `roles.py`, `skills.py` | kind of work and seniority; about 120 technologies |
| `jobkey.py` | which ads are the same job |
| `live.py` | which events count as current |
| `offices.py` | what a company looks for in each city |
| `changes.py` | what grew and what shrank: jobs opened and taken down, only at employers followed all that time |
| `standing.py` | how long ads have been up, which come back with the same text, and the score made of both |
| `adtext.py` | which texts are the same, and where they are kept |
| `history.py` | the weekly record of open jobs by employer, place, kind of work and level |

## Serving and showing

`app/main.py` puts everything behind one address: `/api/...` for the map, HTML pages and feeds (`routers/pages.py`, `routers/job_pages.py`), `/mcp` (`mcp_server.py`). `telegram_bot.py` runs on its own. Russian texts of the pages are in `pagetext.py`, those of the map in `frontend/src/ru.js`.

The map loads a small overview first (`/api/overview`), then all jobs in a columnar form (`/api/map`). In the browser, `dataset.js` filters and counts, `mapLayers.js` draws, and `api.js` hides whether the data comes from a server or from files.

## The tables

| Table | One row is |
|---|---|
| `events` | a job ad or a layoff notice, with `first_seen_at`, `last_seen_at`, `closed_at`, a `confidence` and a link to its source |
| `ingestion_runs` | one run of one source, successful or not |
| `skill_weeks` | how many jobs named a skill in a week |
| `ad_texts` | a text that an ad had: its fingerprint and the day it was first seen |
| `office_weeks` | the open jobs of an employer in one place, by kind of work and level; a new row only when the number changed |

The texts themselves are in a file of their own (`AD_TEXTS`, by default `backend/ad_texts.db`), compressed, once each, without e-mail addresses and telephone numbers. They belong to the employers: the database without them may be published, that file may not.

There is no table of daily totals. The three times of an ad are enough to work out how many jobs were open on any past day:

```
open on day D  =  first_seen_at <= D  and  (closed_at is empty or closed_at > D)
```

## Two ways to run

```mermaid
flowchart TB
    C["The same collection and API code"]
    C --> G["GitHub Actions<br/>collect, call the API, write files"] --> GP["GitHub Pages<br/>map, pages, RSS"]
    C --> SV["Docker or start.py<br/>server and scheduler"] --> ALL["map, pages, RSS,<br/>live API, MCP"]
```

Without a server, the database is kept compressed on the `data` branch between runs. MCP and the live API need a server.
