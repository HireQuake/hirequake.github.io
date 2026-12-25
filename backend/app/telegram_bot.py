"""
New jobs by Telegram.

    TELEGRAM_BOT_TOKEN=... python -m app.telegram_bot            answer messages, send new jobs, stop
    TELEGRAM_BOT_TOKEN=... python -m app.telegram_bot --loop     the same without stopping, for a server

A visitor sends "remote python germany", "nvidia" or "layoffs california", or
presses a button on the map, and gets the new jobs and layoffs that fit after
every collection.

Who follows what is personal. The site's database is published on GitHub, so
subscriptions never go there: they are in a file of their own, encrypted with
a key made from the bot's token (BOT_STATE, by default bot_state.enc). Kept are
the chat number, the searches and when each was last answered, nothing else;
/stop deletes them.
"""
import argparse
import base64
import hashlib
import html
import json
import os
import re
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import urlencode

import requests
from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import func

from .answers import _employer, _plain
from .database import SessionLocal
from .geocode import US_STATE_NAMES
from .live import is_live
from .models import Event, IngestionRun
from .offices import city_name, near, points
from .pagetext import CITIES, COUNTRIES
from .places import _data, country_name, resolve
from .roles import classify
from .routers.pages import STATE_NAMES, _notices, _place, _places, company_index, site_url, slugify
from .skills import SKILLS

MAX_SEARCHES = 10       # per person
MAX_CHATS = 20_000
SHOWN = 8               # jobs in one message
FRESH_DAYS = 14         # a job found late, on a board added today, is not news
FRESH_LAYOFF_DAYS = 60  # states publish their notices weeks later
FILLER = {"in", "and", "jobs", "job", "with", "for", "the", "в", "и", "вакансии", "работа", "engineer"}
FIELDS = ("skill", "role", "work", "level", "country")

WORDS = {
    "remote": ("work", "remote"), "hybrid": ("work", "hybrid"), "onsite": ("work", "onsite"), "on site": ("work", "onsite"),
    "intern": ("level", "intern"), "internship": ("level", "intern"), "junior": ("level", "junior"), "graduate": ("level", "junior"),
    "senior": ("level", "senior"), "staff": ("level", "staff"), "principal": ("level", "staff"), "lead": ("level", "lead"),
    "data": ("role", "data"), "ai": ("role", "ai"), "devops": ("role", "infra"), "cloud": ("role", "infra"), "security": ("role", "security"),
    "design": ("role", "design"), "designer": ("role", "design"), "product": ("role", "product"), "testing": ("role", "qa"),
    "qa": ("role", "qa"), "hardware": ("role", "hardware"), "support": ("role", "support"), "software": ("role", "software"),
    "usa": ("country", "US"), "us": ("country", "US"), "uk": ("country", "GB"), "uae": ("country", "AE"),
    "developer": ("role", "software"), "programmer": ("role", "software"), "разработчик": ("role", "software"), "аналитик": ("role", "data"),
    "analyst": ("role", "data"), "data analyst": ("role", "data"), "data scientist": ("role", "data"),
    "layoffs": ("only", "layoffs"), "layoff": ("only", "layoffs"), "сокращения": ("only", "layoffs"), "увольнения": ("only", "layoffs"),
    "удалённо": ("work", "remote"), "удаленно": ("work", "remote"), "гибрид": ("work", "hybrid"), "офис": ("work", "onsite"),
    "стажёр": ("level", "intern"), "стажер": ("level", "intern"), "стажировка": ("level", "intern"), "джуниор": ("level", "junior"),
    "данные": ("role", "data"), "дизайн": ("role", "design"), "безопасность": ("role", "security"), "тестирование": ("role", "qa"),
}
RUSSIAN_CITIES = {russian.lower(): english for english, russian in reversed(CITIES.items())}
WELL_KNOWN = {name.lower() for name in CITIES}
ALLOWED = {
    "skill": set(SKILLS), "work": {"remote", "hybrid", "onsite"}, "level": {"intern", "junior", "mid", "senior", "staff", "lead"},
    "role": {"software", "ai", "data", "infra", "security", "product", "design", "qa", "hardware", "support", "other"},
}
HELP = ("Send me what you are looking for, for example:\n\n<b>remote python germany</b>\n<b>junior data berlin</b>\n<b>nvidia</b>\n<b>layoffs california</b>\n\n"
        "I know skills, countries, cities, US states, companies, the kind of work, the level and remote, hybrid or on site. "
        "For a company or a city I report new jobs and layoffs. If I take a company for something else, write <b>company</b> before its name.\n\n"
        "/list shows what you follow, /stop deletes everything I know about you.")


# --- searches ----------------------------------------------------------------

class Employers:
    """The names in the database, read once and only when somebody writes a word that is nothing else."""

    def __init__(self, db):
        self.db, self.names = db, None

    def find(self, text):
        """The name as it is written here: the very same one, else the one with most ads."""
        if self.names is None:
            self.names = {}
            rows = self.db.query(Event.company, Event.kind, func.count(Event.id)).filter(Event.confidence != "demo") \
                .group_by(Event.company, Event.kind) if self.db else ()
            for name, kind, n in rows:
                keys = {_plain(name), _employer(name)} if kind == "layoff" else {_plain(name)}
                for key in keys:
                    self.names.setdefault(key, []).append((kind == "hiring", n, name))
        found = self.names.get(_plain(text)) or []
        return next((name for _, _, name in found if name == text), max(found)[2] if found else None)


def _at_city(text):
    place = resolve(text)
    return {"city": text.split(",")[0].strip().title(), "at": [round(place.lat, 3), round(place.lon, 3), place.country]} \
        if place and place.precision == "city" else None


def understand(text, employers=None):
    """"remote python germany" as {"work": "remote", ...}, or None when a word is not understood."""
    employers = employers or Employers(None)
    if m := re.fullmatch(r"\s*(?:company|компания)\s+(.+?)\s*", text, re.I | re.S):
        name = employers.find(m[1])
        return {"company": name} if name else None
    names = {s.lower(): ("skill", s) for s in SKILLS}
    countries = {row[0].lower(): ("country", code) for code, row in _data()["countries"].items()}
    countries |= {name.lower(): ("country", code) for code, name in COUNTRIES.items()}
    names = {**WORDS, **countries, **names}
    written = [w for w in re.split(r"[\s,]+", text.strip()) if w and w.lower() not in FILLER]
    found, i = {}, 0

    def meaning(words):
        phrase = " ".join(words)
        low = phrase.lower()
        if low in names:
            field, value = names[low]
            return {field: value}
        # "New York", "Washington" and "Georgia" are a city, a city and a country.
        state = US_STATE_NAMES.get(low.removesuffix(" state"))
        if state and (low.endswith(" state") or low not in WELL_KNOWN):
            return {"state": state}
        if any(w.lower() in names for w in words):      # "remote berlin" is two things
            return None
        low = RUSSIAN_CITIES.get(low, low).lower()
        if low in WELL_KNOWN:
            return _at_city(low)
        # A company before a small town: there is a Google in Kansas.
        name = employers.find(phrase)
        if name:
            return {"company": name}
        whole = _at_city(low) or (_at_city(f"{words[0]}, {' '.join(words[1:])}") if len(words) > 1 else None)
        if whole and len(words) > 1:
            # "nvidia berlin" is Berlin to resolve(), which passes over what it does not know.
            parts = [_at_city(" ".join(part)) for part in (words[:-1], words[1:])]
            if whole["at"] in [p["at"] for p in parts if p] and words[-1].upper() not in STATE_NAMES:
                return None
        return whole

    while i < len(written):
        for n in range(min(4, len(written) - i), 0, -1):
            new = meaning(written[i:i + n])
            if new and not new.keys() & found.keys():
                found |= new
                i += n
                break
        else:
            return None
    return found or None


def from_link(payload, db=None):
    """
    The search in t.me/<bot>?start=<payload>, made by the map (frontend/src/telegram.js):
    a company "c-<its page>", a city "p-<lat*1000>_<lon*1000>_<country>", or five
    fields in base64, which never begin like the other two.
    """
    if payload.startswith("c-"):
        name = company_index(db).get(payload[2:]) if db else None
        return {"company": name} if name else None
    if m := re.fullmatch(r"p-(-?\d{1,5})_(-?\d{1,6})_([A-Z]{2})", payload):
        lat, lon = int(m[1]) / 1000, int(m[2]) / 1000
        ads = db.query(Event).filter(Event.lat.between(lat - 0.002, lat + 0.002), Event.lon.between(lon - 0.002, lon + 0.002),
                                     Event.country == m[3], Event.location_precision == "city").limit(200).all() if db else []
        name = city_name(ads, points(ads[0])[0]) or (ads[0].city or "").split(",")[0] if ads else None
        return {"city": name, "at": list(points(ads[0])[0])} if name else None
    try:
        parts = base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)).decode().split("|")
    except (ValueError, UnicodeDecodeError):
        return None
    if len(parts) != len(FIELDS):
        return None
    search = {field: value for field, value in zip(FIELDS, parts) if value}
    valid = all(v in ALLOWED[f] if f in ALLOWED else v in _data()["countries"] for f, v in search.items())
    return search if search and valid else None


def name_of(search):
    words = {"remote": "Remote", "hybrid": "Hybrid", "onsite": "On site", "infra": "Cloud & infra", "ai": "AI", "qa": "Testing"}
    as_it_is = ("skill", "company", "city")
    return " · ".join(country_name(search[f]) if f == "country" else STATE_NAMES[search[f]] if f == "state" else search[f] if f in as_it_is
                      else words.get(search[f], search[f].title())
                      for f in ("only", "company", "work", "level", "skill", "role", "city", "state", "country") if f in search)


def with_jobs(search):
    return search.get("only") != "layoffs"


def with_layoffs(search):
    """Of a company or a city both are news. Who looks for Python jobs in Berlin did not ask for them."""
    return not with_jobs(search) or (("company" in search or "city" in search) and not search.keys() & {"skill", "role", "work", "level"})


def _in_area(search, e):
    return search.get("country") in (None, e.country) and ("state" not in search or (e.country == "US" and e.region == search["state"]))


def fits(search, ads):
    """Does one job, given as its ads, fit? Every word has to be true of the same ad."""
    name = search.get("company")

    def ad_fits(e):
        role, level = classify(e.title)
        return ((search.get("skill") is None or search["skill"] in (e.skills or "").split("|")) and search.get("role") in (None, role)
                and search.get("level") in (None, level) and search.get("work") in (None, e.workplace) and _in_area(search, e)
                # ATOMS and Atoms are two employers.
                and (not name or e.company == name or (_plain(e.company) == _plain(name) and e.company.casefold() != name.casefold()))
                and ("at" not in search or tuple(search["at"]) in points(e)))
    return [e for e in ads if ad_fits(e)] if with_jobs(search) else []


def cut_fits(search, e):
    name = search.get("company")
    return (with_layoffs(search) and _in_area(search, e) and (not name or _plain(name) in (_plain(e.company), _employer(e.company)))
            and ("at" not in search or near(search["at"], e)))


def map_link(search):
    if set(search) == {"only", "state"}:
        return f"{site_url()}/layoffs/{slugify(STATE_NAMES[search['state']])}/"
    query = {k: v for k, v in search.items() if k not in ("only", "city", "at", "state")}
    if "at" in search:
        query |= {"lat": search["at"][0], "lon": search["at"][1], "z": 10}
    if not with_jobs(search):
        query["hiring"] = "0"
    elif not with_layoffs(search):
        query["layoffs"] = "0"
    return f"{site_url()}/?" + urlencode(query)


# --- what is remembered ------------------------------------------------------

class State:
    """{"offset": next Telegram update, "number": last search number, "chats": {chat: [{"id", "search", "since"}]}}, encrypted on disk."""

    def __init__(self, path, token):
        self.path = Path(path)
        self.lock = Fernet(base64.urlsafe_b64encode(hashlib.sha256(f"jobmap-bot:{token}".encode()).digest()))
        self.offset, self.number, self.chats = 0, 0, {}
        if self.path.exists():
            try:
                stored = json.loads(self.lock.decrypt(self.path.read_bytes()))
            except InvalidToken:
                # Starting empty would overwrite everybody's searches.
                raise SystemExit(f"{self.path} was written with another bot token. Restore the token or move the file away.")
            self.offset, self.number, self.chats = stored["offset"], stored["number"], stored["chats"]

    def save(self):
        draft = self.path.with_suffix(".new")
        draft.write_bytes(self.lock.encrypt(json.dumps({"offset": self.offset, "number": self.number, "chats": self.chats}).encode()))
        draft.replace(self.path)


# --- Telegram ----------------------------------------------------------------

class Gone(Exception):
    """The person blocked the bot or deleted the account."""


class Telegram:
    def __init__(self, token):
        self.base = f"https://api.telegram.org/bot{token}"

    def call(self, method, **params):
        for _ in range(3):
            try:
                answer = requests.post(f"{self.base}/{method}", json=params, timeout=params.get("timeout", 0) + 30).json()
            except requests.RequestException as error:
                # The address holds the token, and requests writes it into the message.
                raise RuntimeError(f"Telegram did not answer {method}: {type(error).__name__}") from None
            if answer.get("ok"):
                return answer["result"]
            if answer.get("error_code") == 429:
                time.sleep(min(60, answer.get("parameters", {}).get("retry_after", 5)))
                continue
            if answer.get("error_code") == 403 or "chat not found" in answer.get("description", ""):
                raise Gone
            break
        raise RuntimeError(f"Telegram refused {method}: {answer.get('description')}")

    def send(self, chat, text):
        self.call("sendMessage", chat_id=int(chat), text=text, parse_mode="HTML", link_preview_options={"is_disabled": True})
        time.sleep(0.05)        # at most 30 messages a second are allowed


# --- answering ---------------------------------------------------------------

def answer(state, chat, text, now, employers=None):
    """The reply to one message. Changes the state."""
    mine = state.chats.get(chat, [])
    command, _, rest = text.strip().partition(" ")
    command = command.split("@")[0].lower()
    if command == "/stop":
        state.chats.pop(chat, None)
        return "Done. Your searches are deleted."
    if command == "/list":
        if not mine:
            return "You follow nothing yet.\n\n" + HELP
        lines = "\n".join(f"• {html.escape(name_of(s['search']))}  /remove{s['id']}" for s in mine)
        return f"You follow:\n\n{lines}"
    if m := re.fullmatch(r"/remove(\d+)", command):
        # By its own number, never by its place: two are often removed from one list.
        gone = next((s for s in mine if s["id"] == int(m[1])), None)
        if not gone:
            return "There is no search with this number. See /list."
        mine.remove(gone)
        if not mine:
            state.chats.pop(chat, None)
        return f"No more messages about: {html.escape(name_of(gone['search']))}"
    if command == "/start":
        search = from_link(rest.strip(), employers and employers.db) if rest.strip() else None
        if not search:
            return HELP
    elif command.startswith("/"):
        return HELP
    else:
        search = understand(text[:200], employers)
        if not search:
            return "I did not understand every word of that. Not every company is covered here.\n\n" + HELP
    if any(s["search"] == search for s in mine):
        return f"You follow this already: {html.escape(name_of(search))}"
    if len(mine) >= MAX_SEARCHES:
        return f"{MAX_SEARCHES} searches is the most I can keep. Remove one: /list"
    if chat not in state.chats and len(state.chats) >= MAX_CHATS:
        return "I cannot take more people right now. Please use the RSS feeds on the site."
    state.number += 1
    state.chats.setdefault(chat, []).append({"id": state.number, "search": search, "since": now.isoformat(timespec="seconds")})
    news = " and ".join(["new jobs appear"] * with_jobs(search) + ["layoffs are announced"] * with_layoffs(search))
    return (f"You follow: <b>{html.escape(name_of(search))}</b>\nI will write when {news}.\n\n"
            f'<a href="{html.escape(map_link(search))}">Open now on the map</a>')


def read_messages(state, telegram, wait=0, db=None):
    employers = Employers(db)
    updates = telegram.call("getUpdates", offset=state.offset, timeout=wait, allowed_updates=["message"])
    try:
        for update in updates:
            state.offset = update["update_id"] + 1
            message = update.get("message") or {}
            if message.get("text") and message["chat"]["type"] == "private":
                chat = str(message["chat"]["id"])
                try:
                    telegram.send(chat, answer(state, chat, message["text"], datetime.utcnow(), employers))
                except Gone:
                    state.chats.pop(chat, None)
                except RuntimeError as error:       # the others still get their answers
                    print(f"one reply was not sent: {error}")
    finally:
        if updates:
            state.save()
    return len(updates)


# --- new jobs ----------------------------------------------------------------

def new_jobs(db, since, now):
    """Jobs seen for the first time after `since`, as lists of ads. A known job that opens in one more city is not new."""
    fresh = (db.query(Event).filter(Event.kind == "hiring", Event.confidence != "demo", is_live(db), Event.first_seen_at > since,
                                    Event.event_date >= now - timedelta(days=FRESH_DAYS)).order_by(Event.event_date.desc(), Event.id.desc()).all())
    keys = list({e.job_key for e in fresh if e.job_key})
    known = set()
    for i in range(0, len(keys), 500):
        known.update(k for (k,) in db.query(Event.job_key).filter(Event.job_key.in_(keys[i:i + 500]), Event.first_seen_at <= since))
    jobs = {}
    for e in fresh:
        if e.job_key not in known:
            jobs.setdefault(e.job_key or e.id, []).append(e)
    return list(jobs.values())


def new_layoffs(db, since, now):
    return _notices(db).filter(Event.first_seen_at > since, Event.event_date >= now - timedelta(days=FRESH_LAYOFF_DAYS)).all()


def layoff_message(search, cuts):
    lines = []
    for e in cuts[:SHOWN]:
        people = f"{e.headcount:,} {'person' if e.headcount == 1 else 'people'}" if e.headcount else "number not stated"
        source = f' · <a href="{html.escape(e.source_url, quote=True)}">source</a>' if re.match(r"https?://", e.source_url or "") else ""
        lines.append(f"• <b>{html.escape(e.company[:60])}</b>: {people}\n  {html.escape(_place(e)[:100])}, {e.event_date:%Y-%m-%d}{source}")
    more = f"\n\nand {len(cuts) - SHOWN} more" if len(cuts) > SHOWN else ""
    subject = name_of({k: v for k, v in search.items() if k != "only"})
    return (f"<b>{len(cuts)} new layoff notice{'s' * (len(cuts) != 1)}{': ' + html.escape(subject) if subject else ''}</b>\n\n" + "\n\n".join(lines) + more
            + f'\n\n<a href="{html.escape(map_link(search))}">On the site</a> · /list')


def message_for(search, jobs):
    lines = []
    for ads in jobs[:SHOWN]:
        title = html.escape((ads[0].title or "Open job")[:120])
        url = ads[0].source_url or ""
        title = f'<a href="{html.escape(url, quote=True)}">{title}</a>' if re.match(r"https?://", url) else title
        lines.append(f"• {title}\n  {html.escape(ads[0].company[:60])}, {html.escape(_places(ads)[:100])}")
    more = f"\n\nand {len(jobs) - SHOWN} more" if len(jobs) > SHOWN else ""
    return (f"<b>{len(jobs)} new: {html.escape(name_of(search))}</b>\n\n" + "\n\n".join(lines) + more
            + f'\n\n<a href="{html.escape(map_link(search))}">All on the map</a> · /list')


def collecting(db, now=None):
    """
    All jobs of a run carry the time it began. Looked at half way, the rest of
    them would count as already sent. A run that died stays "running", so only
    for a while.
    """
    since = (now or datetime.utcnow()) - timedelta(hours=2)
    return db.query(IngestionRun.id).filter(IngestionRun.status == "running", IngestionRun.started_at >= since).first() is not None


def send_new_jobs(state, telegram, db, now=None):
    now = now or datetime.utcnow()
    stamps = {s["since"] for searches in state.chats.values() for s in searches}
    by_stamp = {stamp: new_jobs(db, datetime.fromisoformat(stamp), now) for stamp in stamps}
    cuts_by_stamp = {stamp: new_layoffs(db, datetime.fromisoformat(stamp), now) for stamp in stamps}
    # Until the moment of the newest job and not until now: a run stores its jobs
    # under the time it began.
    seen = db.query(Event.first_seen_at).filter(Event.first_seen_at.isnot(None)).order_by(Event.first_seen_at.desc()).limit(1).scalar()
    sent = 0
    for chat, searches in list(state.chats.items()):
        try:
            for s in searches:
                jobs = [ads for ads in (fits(s["search"], ads) for ads in by_stamp[s["since"]]) if ads]
                if jobs:
                    telegram.send(chat, message_for(s["search"], jobs))
                    sent += 1
                cuts = [e for e in cuts_by_stamp[s["since"]] if cut_fits(s["search"], e)]
                if cuts:
                    telegram.send(chat, layoff_message(s["search"], cuts))
                    sent += 1
                if seen and seen.isoformat(timespec="seconds") > s["since"]:
                    s["since"] = (seen + timedelta(seconds=1)).isoformat(timespec="seconds")
        except Gone:
            state.chats.pop(chat, None)
        except RuntimeError as error:
            print(f"one chat was skipped: {error}")      # it is tried again next time
        state.save()                                     # nobody gets the same jobs twice
    return sent


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--loop", action="store_true")
    args = parser.parse_args()
    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    if not token:
        sys.exit("TELEGRAM_BOT_TOKEN is not set. Create a bot with @BotFather and put its token there.")
    telegram, state = Telegram(token), State(os.getenv("BOT_STATE", "bot_state.enc"), token)
    pace = "at once" if args.loop else "when the jobs are updated, twice a day"
    try:
        telegram.call("setMyDescription", description="New tech jobs from the employers' own job boards, and official layoff notices. Send what you "
                      f"want to follow, for example: remote python germany, nvidia, layoffs california. I answer {pace}.")
    except (RuntimeError, Gone) as error:       # nice to have
        print(error)
    checked = 0.0
    while True:
        db = SessionLocal()
        try:
            count = read_messages(state, telegram, wait=50 if args.loop else 0, db=db)
            # Telegram hands out 100 at a time and forgets the rest after a day.
            while not args.loop and (more := read_messages(state, telegram, db=db)):
                count += more
            if time.monotonic() - checked > 600 or not args.loop:
                checked = time.monotonic()
                if args.loop and collecting(db):
                    continue
                print(f"{count} messages read, {send_new_jobs(state, telegram, db)} sent to {len(state.chats)} people")
        except RuntimeError as error:
            if not args.loop:
                sys.exit(str(error))
            print(error)
            time.sleep(30)
        finally:
            db.close()
        if not args.loop:
            break


if __name__ == "__main__":
    main()
