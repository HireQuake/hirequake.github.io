# Deploying Hire Quake live

## Free, without a server: GitHub Pages

The map can run entirely on GitHub. In your copy of the repository:

1. Settings → Pages → Source: **GitHub Actions**.
2. Settings → Secrets and variables → Actions → Variables: add `LIVE` with the value `on`.
3. Actions → **live** → Run workflow.

`.github/workflows/live.yml` then collects data twice a day, and after each push to `main` that changes the code. Without `LIVE` it runs only when started by hand. The database lives on the `data` branch: deleting that branch deletes the collected history.
GitHub pauses schedules after 60 days without activity in the repository; one click on the Actions page resumes them.

### New jobs in Telegram (optional)

1. Write to @BotFather in Telegram: `/newbot`. It gives a token and the name you chose.
2. Settings → Secrets and variables → Actions: a **secret** `TELEGRAM_BOT_TOKEN` with the token, and a **variable** `TELEGRAM_BOT_NAME` with the name, without `@`.

From the next run on, the map shows "New ones in Telegram" next to the filters and "Telegram" on the cards of companies and cities. There is no server, so the bot reads its messages and sends new jobs only when the workflow runs, twice a day. On a server, `python -m app.telegram_bot --loop` answers at once; keep the file named by `BOT_STATE` on a permanent disk.

Subscriptions are stored on the public `data` branch encrypted with a key made from the token. A new token cannot read them: delete `bot_state.enc` from that branch and people subscribe again.

## With a server and a database

One Docker image serves the map, the pages and the API from the same address.

**Any machine with Docker.** Create `.env` next to `docker-compose.yml`:

```
POSTGRES_PASSWORD=<a long random password>
SITE_URL=https://your.domain
PULSEMAP_CONTACT=you@example.com
```

Then `docker compose up --build -d`. The site listens on port 8000; put Caddy, nginx or a Cloudflare tunnel in front of it for HTTPS and set `FORWARDED_ALLOW_IPS` to the proxy's address, otherwise all visitors share one rate limit.

**Render.** New > Blueprint > this repository. `render.yaml` creates the site, a PostgreSQL database and a collection job that runs every 6 hours. Set `SITE_URL` to the address Render gives you. Check the current prices: the collection job and the database are paid after any trial.

The first collection downloads the full text of every Greenhouse ad to read its salary: several hundred megabytes, once. Later runs fetch texts only for boards with new ads.

Migrations run on every start. Settings:

| Variable | Default | Meaning |
|---|---|---|
| `DATABASE_URL` | local SQLite file | `postgres://` and `postgresql://` both work |
| `SITE_URL` | `http://localhost:8000` | absolute links in feeds and the sitemap |
| `API_RATE_LIMIT` | `240/minute` | per visitor address |
| `MCP_RATE_LIMIT` | `600/minute` | the same for `/mcp`; all users of one assistant share its few addresses |
| `ALLOWED_ORIGINS` | `*` | who may call the API from another site |
| `AD_TEXTS` | `backend/ad_texts.db` | the file for the texts of the ads, about 500 MB; `off` keeps only their fingerprints. Never publish it |
| `PULSEMAP_CONTACT`, `GDELT_CONTACT` | empty | how data sources can reach you |

After a deployment, `/api/health` must say `ok` and `/api/sources` shows which sources answer.

## Claude and ChatGPT (MCP)

The server answers assistants at `https://your.domain/mcp`. It has to be reachable from the internet over HTTPS, so this does not work on GitHub Pages, which only serves files. With all sources the process needs about 800 MB of memory, more than the smallest plans of many hosts.

- **Claude**: Settings > Connectors > add a custom connector, with that address and no sign-in.
- **ChatGPT**: developer mode in the settings, then a new connector with that address and no authentication. Which plans have it changes; see OpenAI's help.

**On your own computer**, without a server, Claude Desktop can start it itself from a copy of this repository with a filled database. In `claude_desktop_config.json`:

```json
{"mcpServers": {"pulsemap": {"command": "python", "args": ["-m", "app.mcp_server"],
  "env": {"PYTHONPATH": "C:/path/to/jobmap/backend", "DATABASE_URL": "sqlite:///C:/path/to/jobmap/backend/jobmap.db"}}}}
```

The first question takes about half a minute, because the open jobs are read into memory.
