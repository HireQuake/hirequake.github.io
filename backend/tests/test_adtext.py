"""The texts of ads: what is stored, where, and what counts as the same text."""
import sqlite3

import pytest
import sqlalchemy as sa
from sqlalchemy.orm import sessionmaker

from app import adtext
from app.models import AdText, Base, Event
from ingestion import apply_rules
from ingestion.upsert import upsert_events
from tests.test_pages import NOW

LONG = "We are looking for an engineer who builds services in Go and runs them. " * 12


@pytest.fixture
def db():
    engine = sa.create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with sessionmaker(bind=engine, autoflush=False)() as session:
        yield session


def _ad(key="a", text=LONG, **kw):
    return {"kind": "hiring", "company": "Acme", "title": "Go Engineer", "source_name": "ashby", "confidence": "high", "dedupe_key": key, "text": text, **kw}


def test_a_fingerprint_ignores_numbers_and_layout_but_not_words():
    assert adtext.fingerprint(LONG) == adtext.fingerprint("REQ-1234 " .replace("REQ-", "") + LONG.upper().replace(". ", " ;\n"))
    assert adtext.fingerprint(LONG) != adtext.fingerprint(LONG + "Kubernetes")
    assert adtext.fingerprint("See our site") == adtext.fingerprint("") == adtext.TOO_SHORT
    assert adtext.fingerprint("バックエンドエンジニアを募集しています。" * 30)       # no spaces, still a text


def test_a_changed_text_is_one_more_row_and_the_same_text_none(db):
    upsert_events(db, [_ad()], seen_at=NOW)
    upsert_events(db, [_ad()], seen_at=NOW)
    upsert_events(db, [_ad(text=None)], seen_at=NOW)         # not read this time
    assert db.query(AdText).count() == 1
    upsert_events(db, [_ad(text=LONG + "Rust")], seen_at=NOW)
    upsert_events(db, [_ad()], seen_at=NOW)                  # back to the first text
    db.commit()
    assert db.query(AdText).count() == 2
    assert db.query(Event).one().text_hash == adtext.fingerprint(LONG)


def test_the_text_goes_to_its_own_file_without_contacts(db, tmp_path, monkeypatch):
    path = tmp_path / "texts" / "ads.db"
    monkeypatch.setenv("AD_TEXTS", str(path))
    text = LONG + "Pay: $120,000 - $150,000. Ask jane.doe@acme.example or +49 (0)89 1234-567, 0171 2345678."
    upsert_events(db, [_ad("a", text), _ad("b", text)], seen_at=NOW)        # one text, two cities
    db.commit()
    stored = adtext.read(adtext.fingerprint(text))
    assert "$120,000 - $150,000" in stored and "jane.doe" not in stored and "1234" not in stored and "2345678" not in stored
    assert sqlite3.connect(path).execute("SELECT count(*) FROM texts").fetchone() == (1,)
    # The main database is published: no column of it may hold the text.
    for table in Base.metadata.sorted_tables:
        assert not any("builds services" in str(value) for row in db.execute(table.select()) for value in row), table.name


def test_nothing_is_written_when_switched_off(db, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("AD_TEXTS", "off")
    upsert_events(db, [_ad()], seen_at=NOW)
    assert db.query(Event).count() == 0 or adtext.read(adtext.fingerprint(LONG)) is None
    assert not list(tmp_path.iterdir())


def test_a_deleted_ad_takes_its_fingerprints_along(db):
    upsert_events(db, [_ad(title="Warehouse Cleaner")], seen_at=NOW)
    db.commit()
    assert apply_rules.run(db)[0] == 1
    assert db.query(AdText).count() == 0
