"""
Shared insert/touch logic for every ingestion pipeline.

Previously each fetcher did this inline:

    if db.query(Event).filter(Event.dedupe_key == key).first():
        skipped += 1
        continue

-- a *skip*. Re-seeing a posting produced no record at all, so the database
could say "this posting exists" but never "it still exists as of today", and
therefore never "it stopped existing". That's the difference between a
photograph and a film, and the film is the part nobody can buy retroactively.

Now a re-seen posting is *touched*: `last_seen_at` moves forward. Combined
with the stale-close pass (see `close_stale.py`), that yields a real
lifecycle -- opened, still open, closed -- which is what hiring-velocity
signal is computed from.

Note `skipped` is still returned under that name, and still means "not
newly inserted", so existing callers, printed output and the
`ingestion_runs` bookkeeping keep their previous meaning.
"""
from datetime import datetime, timezone

from app import adtext
from app.canonical import known_as
from app.jobkey import key_of
from app.models import AdText, Event


_DETAILS = ("workplace", "salary_min", "salary_max", "salary_currency", "salary_period", "detailed_at", "skills")
LOOKUP = 500
_PRECISION = {"country": 1, "state": 2, "county": 3, "city": 4}


_LIMITS = {c.name: c.type.length for c in Event.__table__.columns
           if getattr(c.type, "length", None) and c.name != "dedupe_key"}


def _storable(ev):
    """
    Fit text to its column.

    SQLite ignores VARCHAR lengths and PostgreSQL does not: one location like
    "Remote, Canada; Remote, United Kingdom; ..." over 120 characters failed
    the whole batch there. PostgreSQL also refuses NUL characters.
    """
    out = {}
    for key, value in ev.items():
        if isinstance(value, str):
            value = value.replace("\x00", "")
            limit = _LIMITS.get(key)
            if limit and len(value) > limit:
                value = value[:limit - 1].rstrip() + "…"
        elif isinstance(value, datetime) and value.tzinfo:
            # The columns hold UTC without a zone; dropping "-04:00" shifted times.
            value = value.astimezone(timezone.utc).replace(tzinfo=None)
        out[key] = known_as(value) if key == "company" else value
    return out


def _refresh_location(row, ev):
    """
    Let a better geocoder correct rows that are already stored.

    Without this a fix to the lookup only helps new filings, and every old one
    keeps its wrong point forever. Never replaces a precise place by a vaguer one.
    """
    new = _PRECISION.get(ev.get("location_precision"), 0)
    if new and new >= _PRECISION.get(row.location_precision, 0):
        for field in ("lat", "lon", "region", "country", "location_precision"):
            setattr(row, field, ev.get(field))
    if ev.get("source_url") and not row.source_url:
        row.source_url = ev["source_url"]


def upsert_events(db, events, seen_at=None):
    """
    Insert new events, touch `last_seen_at` on ones already known.

    Returns (inserted, touched). Does not commit -- the caller owns the
    transaction, same as before.
    """
    seen_at = seen_at or datetime.utcnow()
    inserted = 0
    touched = 0

    # Keys added during *this* call, not yet flushed.
    #
    # Real bug, caught live on Texas's 2,368-row export: the existence check
    # below is a SELECT, so two rows in the same batch sharing a dedupe_key
    # both find nothing, both get added, and the INSERT then dies on
    # `UNIQUE constraint failed: events.dedupe_key`. Because it fails at
    # flush time rather than per row, SQLAlchemy rolls back the *entire*
    # transaction -- 2,368 good rows lost to one duplicate pair. That is the
    # same whole-batch-loss failure the Meta collision caused before, so it
    # gets a guard here, in the shared path, rather than a fix in one fetcher.
    pending = set()

    events = [_storable(ev) for ev in events]
    # The text is not a column: only its fingerprint is, see app/adtext.py.
    texts, new_texts = {}, []

    def note_text(row, text):
        if text is None:
            return
        key = adtext.fingerprint(text)
        if key and key != row.text_hash:
            texts[key] = text
            new_texts.append((row, key, row.text_hash is None))
        row.text_hash = key

    # Looked up together: one query per row took minutes at 100,000 postings.
    keys = [ev["dedupe_key"] for ev in events if ev.get("dedupe_key")]
    stored = {}
    for i in range(0, len(keys), LOOKUP):
        stored.update((row.dedupe_key, row) for row in db.query(Event).filter(Event.dedupe_key.in_(keys[i:i + LOOKUP])))

    for ev in events:
        key = ev.get("dedupe_key")
        text = ev.pop("text", None)

        if key and key in pending:
            # Identical on every identifying field to a row already staged in
            # this batch. Counted as touched (i.e. "not newly inserted"),
            # which is what it is.
            touched += 1
            continue

        existing = stored.get(key)

        if existing:
            existing.last_seen_at = seen_at
            _refresh_location(existing, ev)
            note_text(existing, text)
            for field in _DETAILS:
                if ev.get(field) is not None:
                    setattr(existing, field, ev[field])
            published = ev.get("event_date")
            if existing.kind == "hiring" and published and existing.event_date and published < existing.event_date:
                existing.event_date = published
            # Seeing a posting again means it's live right now. If a previous
            # run wrongly closed it (a partial fetch, a source that briefly
            # dropped entries, a transient outage) this is the correction --
            # a reopened posting is far more plausible than a posting that
            # rose from the dead, and leaving it closed would understate
            # every open-count derived from it.
            if existing.closed_at is not None:
                existing.closed_at = None
            if existing.first_seen_at is None:
                existing.first_seen_at = existing.ingested_at or seen_at
            if existing.kind == "hiring":
                existing.company = ev.get("company") or existing.company     # a corrected name reaches old ads
                existing.job_key = key_of(existing)
            touched += 1
            continue

        row = Event(**ev)
        # Only set these if the fetcher didn't supply them, so a pipeline
        # backfilling historical data can state its own timestamps.
        if row.first_seen_at is None:
            row.first_seen_at = seen_at
        if row.last_seen_at is None:
            row.last_seen_at = seen_at
        if row.kind == "hiring":
            row.job_key = key_of(row)
        note_text(row, text)
        db.add(row)
        if key:
            pending.add(key)
        inserted += 1

    # So that the next call finds them: the application's sessions do not flush by themselves.
    db.flush()
    for row, key, first in new_texts:
        if first or not db.get(AdText, (row.id, key)):      # an ad can return to an earlier text
            db.add(AdText(event_id=row.id, text_hash=key, first_seen_at=seen_at))
    db.flush()
    adtext.keep(texts, seen_at)
    return inserted, touched
