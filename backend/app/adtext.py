"""
The texts of the ads: a fingerprint for everybody, the text itself only here.

What an ad asks for changes, and a job that is taken down can come back under a
new number. Both show only in the text, and a text that was not kept cannot be
had later. But the main database is published with the live site (the `data`
branch), and the texts belong to the employers. So:

- the main database gets a fingerprint of 16 characters per ad, and one more
  row in `ad_texts` each time it changes;
- the texts go to a file of their own, named by AD_TEXTS, that nothing publishes.
  "off" keeps none.

E-mail addresses and telephone numbers are taken out before a text is stored.

The first 27,000 texts took 4.7 KB each when compressed, so all of them need about 500 MB.
"""
import hashlib
import os
import re
import sqlite3
import zlib
from contextlib import closing
from datetime import datetime
from pathlib import Path

FEWEST_WORDS = 60       # less than that is the company's boilerplate or "see our site"
TOO_SHORT = ""          # read, but not usable; None means that the text was never read
_DEFAULT = Path(__file__).resolve().parents[1] / "ad_texts.db"


def fingerprint(text):
    """Equal for texts that differ only in numbers, punctuation and layout: a new requisition number is not a new job."""
    words = re.findall(r"[^\W\d_]+", (text or "").casefold())
    # Japanese and Chinese are written without spaces: a few long "words".
    if len(words) < FEWEST_WORDS and sum(map(len, words)) < FEWEST_WORDS * 6:
        return TOO_SHORT
    return hashlib.sha256(" ".join(words).encode()).hexdigest()[:16]


_CONTACT = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+|(?<![\w$€£¥,.])(?:\+|\(0|0)[\d\s()/.-]{7,}\d")


def without_contacts(text):
    return _CONTACT.sub("[…]", text)


def _path():
    chosen = os.getenv("AD_TEXTS", str(_DEFAULT)).strip()
    return None if chosen.lower() in ("", "off", "0", "no") else chosen


def keep(texts, now=None):
    """Store {fingerprint: text}; one that is known already is not written again."""
    path = _path()
    rows = [(key, zlib.compress(without_contacts(text).encode(), 9), (now or datetime.utcnow()).isoformat(timespec="seconds")) for key, text in texts.items() if key]
    if not path or not rows:
        return 0
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path, timeout=30)) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS texts (hash TEXT PRIMARY KEY, body BLOB NOT NULL, first_seen_at TEXT NOT NULL) WITHOUT ROWID")
        before = db.total_changes
        db.executemany("INSERT OR IGNORE INTO texts VALUES (?, ?, ?)", rows)
        return db.total_changes - before


def read(key):
    """The text with this fingerprint, or None when it is not kept here."""
    path = _path()
    if not path or not key or not os.path.exists(path):
        return None
    with closing(sqlite3.connect(path, timeout=30)) as db:
        found = db.execute("SELECT body FROM texts WHERE hash = ?", (key,)).fetchone()
    return zlib.decompress(found[0]).decode() if found else None
