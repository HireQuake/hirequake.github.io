# Contributing

Bug reports, missing companies, new countries and corrections are all useful. For anything larger than a fix, open an issue first, so that we agree on the approach.

## Set up

```bash
pip install -r backend/requirements.txt
cd frontend && npm install && cd ..
```

Two terminals while you work:

```bash
cd backend && uvicorn app.main:app --reload
cd frontend && npm run dev
```

## Add a company

If it uses a supported job board, one line in `backend/ingestion/companies.py` is enough: the board's name is the part of its address after the vendor, such as `stripe` in `boards.greenhouse.io/stripe`.

## Add a source

1. **Check that it may be read.** Both `robots.txt` and the terms of the site have to allow it. A "403" is an answer, not an obstacle. Write in the module what you checked.
2. Write `backend/ingestion/<name>_fetcher.py`. `czech_fetcher.py` is a good example.
3. Pass the events to `upsert_events`, and call `close_stale` only when the source answered completely.
4. Call it from `backend/run_ingest.py`.
5. Add a test with a small saved answer. Tests must not use the internet.

## Before a pull request

```bash
cd backend && python -m pytest tests/ -q
cd frontend && npm test && npm run build
```

If you changed `app/models.py`, add a migration: CI compares the two. If a number on the site changes, say in the pull request why the new one is right.
