"""The bot against a stand-in for Telegram: nothing here goes to the network."""
import base64
from datetime import datetime, timedelta

import pytest

from app import telegram_bot as bot
from app.models import Event, IngestionRun
from tests.test_live_view import session  # noqa: F401

NOW = datetime(2026, 12, 24, 12)
TOKEN = "123:abc"


class Fake:
    def __init__(self, *texts, gone=()):
        self.updates = [{"update_id": i, "message": {"text": t, "chat": {"id": 7, "type": "private"}}} for i, t in enumerate(texts, 1)]
        self.sent, self.gone = [], gone

    def call(self, method, offset=0, **_):
        return [u for u in self.updates if u["update_id"] >= offset]

    def send(self, chat, text):
        if chat in self.gone:
            raise bot.Gone
        self.sent.append((chat, text))


@pytest.fixture
def state(tmp_path):
    return bot.State(tmp_path / "s.enc", TOKEN)


def add(db, key, **kw):
    db.add(Event(**{**dict(kind="hiring", company="Acme", title="Software Engineer", country="DE", city="Berlin", skills="Go|Python",
                           workplace="remote", event_date=NOW, first_seen_at=NOW, last_seen_at=NOW, source_name="ashby", confidence="high",
                           source_url=f"https://jobs.example/{key}", dedupe_key=key, job_key=key), **kw}))
    db.commit()


def test_phrases():
    assert bot.understand("Remote python jobs in Germany") == {"work": "remote", "skill": "Python", "country": "DE"}
    assert bot.understand("junior data, uk") == {"level": "junior", "role": "data", "country": "GB"}
    assert bot.understand("united arab emirates go") == {"country": "AE", "skill": "Go"}
    assert bot.understand("remote florist") is None and bot.understand("") is None


def test_link_from_the_map_is_checked():
    link = lambda text: base64.urlsafe_b64encode(text.encode()).decode().rstrip("=")  # noqa: E731
    assert bot.from_link(link("C++||remote||DE")) == {"skill": "C++", "work": "remote", "country": "DE"}
    for bad in ("<b>||||", "||||", "Go|x", "||||ZZ"):
        assert bot.from_link(link(bad)) is None
    assert bot.from_link("%%%") is None


def test_follow_list_remove_stop(state):
    web = Fake("remote python germany", "remote python germany", "rust", "/list", "/remove1", "/stop", "something odd")
    assert bot.read_messages(state, web) == 7
    texts = [t for _, t in web.sent]
    assert "You follow: <b>Remote · Python · Germany</b>" in texts[0] and "already" in texts[1]
    assert "Remote · Python · Germany  /remove1" in texts[3] and "Rust  /remove2" in texts[3]
    assert "No more" in texts[4] and "deleted" in texts[5] and "did not understand" in texts[6]
    assert state.chats == {}
    assert bot.read_messages(state, web) == 0       # not answered twice


def test_only_new_fitting_jobs_are_sent_and_once(state, session):  # noqa: F811
    db = session()
    before = NOW - timedelta(days=1)
    state.chats = {"7": [{"search": {"skill": "Python", "work": "remote"}, "since": (NOW - timedelta(hours=6)).isoformat()}]}
    add(db, "new"), add(db, "other", skills="Rust"), add(db, "office", workplace="onsite"), add(db, "known", first_seen_at=before)
    add(db, "board added today", event_date=NOW - timedelta(days=90)), add(db, "closed", closed_at=NOW)
    add(db, "city two", job_key="known")            # one more city of a job already sent
    web = Fake()
    assert bot.send_new_jobs(state, web, db, NOW) == 1
    assert "1 new: Remote · Python" in web.sent[0][1] and "jobs.example/new" in web.sent[0][1]
    assert bot.send_new_jobs(state, web, db, NOW) == 0
    add(db, "later", first_seen_at=NOW + timedelta(hours=6))
    assert bot.send_new_jobs(state, web, db, NOW + timedelta(hours=6)) == 1


def test_waits_for_a_running_collection(session):  # noqa: F811
    db = session()
    assert not bot.collecting(db, NOW)
    db.add(IngestionRun(source_name="ashby", status="running", started_at=NOW - timedelta(hours=9)))
    db.commit()
    assert not bot.collecting(db, NOW)       # it died
    db.add(IngestionRun(source_name="ashby", status="running", started_at=NOW - timedelta(minutes=5)))
    db.commit()
    assert bot.collecting(db, NOW)


def test_text_of_ads_cannot_break_the_message():
    event = Event(title="<b>x", company="A & B", city="C<", country="DE", source_url="javascript:1")
    text = bot.message_for({"skill": "C++"}, [[event]])
    assert "&lt;b&gt;x" in text and "A &amp; B" in text and "javascript" not in text


def test_people_who_blocked_the_bot_are_forgotten(state, session):  # noqa: F811
    db = session()
    add(db, "new")
    since = (NOW - timedelta(hours=1)).isoformat()
    state.chats = {"7": [{"search": {"skill": "Go"}, "since": since}], "8": [{"search": {"skill": "Go"}, "since": since}]}
    web = Fake(gone=("7",))
    assert bot.send_new_jobs(state, web, db, NOW) == 1
    assert list(state.chats) == ["8"]


def test_subscriptions_are_unreadable_without_the_token(state, tmp_path):
    state.chats = {"987654321": [{"search": {"skill": "Go"}, "since": "x"}]}
    state.save()
    raw = (tmp_path / "s.enc").read_bytes()
    assert b"987654321" not in raw and b"skill" not in raw
    assert bot.State(tmp_path / "s.enc", TOKEN).chats == state.chats
    with pytest.raises(SystemExit):
        bot.State(tmp_path / "s.enc", "999:other")


def test_the_token_never_reaches_an_error_message(monkeypatch):
    def fail(url, **_):
        raise bot.requests.ConnectionError(f"cannot reach {url}")
    monkeypatch.setattr(bot.requests, "post", fail)
    with pytest.raises(RuntimeError) as error:
        bot.Telegram(TOKEN).call("getMe")
    assert TOKEN not in str(error.value)


def test_two_searches_removed_from_one_list_are_those_two(state):
    bot.read_messages(state, Fake("python", "rust", "java", "/list", "/remove1", "/remove2"))
    assert [s["search"] for s in state.chats["7"]] == [{"skill": "Java"}]


def test_a_failed_reply_stops_nobody_else_and_is_remembered(state):
    class Flaky(Fake):
        def send(self, chat, text):
            if not self.sent and not self.failed:
                self.failed = True
                raise RuntimeError("Telegram refused sendMessage")
            super().send(chat, text)
    web = Flaky("python", "rust")
    web.failed = False
    assert bot.read_messages(state, web) == 2
    assert len(web.sent) == 1
    again = bot.State(state.path, TOKEN)
    assert again.offset == 3 and len(again.chats["7"]) == 2 and again.number == 2


def test_a_scheduled_run_reads_every_message_and_survives_a_refused_description(monkeypatch, tmp_path, session):  # noqa: F811
    class Many(Fake):
        def call(self, method, offset=0, **_):
            if method == "setMyDescription":
                raise RuntimeError("timeout")
            return super().call(method, offset)[:100]
    web = Many(*["python"] * 250)
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", TOKEN)
    monkeypatch.setenv("BOT_STATE", str(tmp_path / "s.enc"))
    monkeypatch.setattr(bot, "Telegram", lambda token: web)
    monkeypatch.setattr(bot, "SessionLocal", session)
    monkeypatch.setattr("sys.argv", ["bot"])
    bot.main()
    assert len(web.sent) == 250


# --- companies, cities and layoffs ---------------------------------------------

BERLIN = [52.524, 13.411, "DE"]
NOTICE = dict(kind="layoff", title="WARN notice", headcount=120, country="US", region="CA", city="San Jose", lat=37.339, lon=-121.895, skills=None,
              workplace=None, location_precision="city", job_key=None, source_name="warn_act")


@pytest.fixture
def filled(session):  # noqa: F811
    db = session()
    place = dict(lat=52.524, lon=13.411, location_precision="city", city="Berlin, Germany")
    add(db, "n1", company="NVIDIA", **place), add(db, "n2", company="NVIDIA", title="Data Analyst", lat=48.137, lon=11.575, location_precision="city", city="Munich, Germany")
    add(db, "g", company="Google", **place), add(db, "cut", company="Nvidia Corporation", **NOTICE)
    return db


def test_companies_cities_states_and_layoffs_are_understood(filled):
    words = bot.Employers(filled)
    said = lambda text: bot.understand(text, words)  # noqa: E731
    assert said("nvidia") == {"company": "NVIDIA"} and said("Company Google") == {"company": "Google"}
    assert said("google") == {"company": "Google"}          # and not the one in Kansas
    assert said("remote python Berlin") == {"work": "remote", "skill": "Python", "city": "Berlin", "at": BERLIN}
    assert said("nvidia berlin") == {"company": "NVIDIA", "city": "Berlin", "at": BERLIN}
    assert said("layoffs california") == {"only": "layoffs", "state": "CA"} and said("layoffs") == {"only": "layoffs"}
    assert said("georgia") == {"country": "GE"} and said("georgia state") == {"state": "GA"}
    assert said("new york")["city"] == "New York" and said("layoffs new york state")["state"] == "NY"
    assert said("сокращения германия") == {"only": "layoffs", "country": "DE"} and said("вакансии в Алматы")["city"] == "Almaty"
    assert said("python developer") == {"skill": "Python", "role": "software"} and said("junior data analyst") == {"level": "junior", "role": "data"}
    assert said("company nobody knows") is None and said("remote florist") is None


def test_buttons_on_the_cards(filled):
    assert bot.from_link("c-nvidia", filled) == {"company": "NVIDIA"} and bot.from_link("c-nobody", filled) is None
    assert bot.from_link("p-52524_13411_DE", filled) == {"city": "Berlin", "at": BERLIN}
    assert bot.from_link("p-0_0_DE", filled) is None and bot.from_link("p-52524_13411_DE") is None


def test_a_company_reports_jobs_and_layoffs(state, filled):
    since = (NOW - timedelta(hours=1)).isoformat()
    follow = lambda **search: {"search": search, "since": since}  # noqa: E731
    state.chats = {"1": [follow(company="NVIDIA")], "2": [follow(city="Berlin", at=BERLIN)], "3": [follow(only="layoffs", state="CA")],
                   "4": [follow(only="layoffs", state="TX")], "5": [follow(company="NVIDIA", city="Berlin", at=BERLIN)], "6": [follow(country="US")]}
    web = Fake()
    assert bot.send_new_jobs(state, web, filled, NOW) == 5
    got = {}
    for chat, text in web.sent:
        got.setdefault(chat, []).append(text)
    assert "2 new: NVIDIA" in got["1"][0] and "1 new layoff notice: NVIDIA" in got["1"][1] and "120 people" in got["1"][1]
    assert "2 new: Berlin" in got["2"][0] and "1 new layoff notice: California" in got["3"][0] and "layoffs/california/" in got["3"][0]
    assert "1 new: NVIDIA · Berlin" in got["5"][0] and not {"4", "6"} & got.keys()
    assert bot.send_new_jobs(state, web, filled, NOW) == 0


def test_a_late_notice_is_news_and_an_old_one_is_not(state, filled):
    state.chats = {"1": [{"search": {"only": "layoffs"}, "since": NOW.isoformat()}]}
    later = NOW + timedelta(hours=2)
    add(filled, "late", **{**NOTICE, "company": "Late"}, first_seen_at=later, event_date=NOW - timedelta(days=30))
    add(filled, "old", **{**NOTICE, "company": "Old"}, first_seen_at=later, event_date=NOW - timedelta(days=300))
    web = Fake()
    assert bot.send_new_jobs(state, web, filled, later) == 1 and "Late" in web.sent[0][1] and "Old" not in web.sent[0][1]


def test_the_reply_says_what_will_come(state, filled):
    web = Fake("nvidia", "layoffs california", "python berlin", "/start c-google", "/list")
    bot.read_messages(state, web, db=filled)
    texts = [t for _, t in web.sent]
    assert "new jobs appear and layoffs are announced" in texts[0] and "when layoffs are announced" in texts[1] and "when new jobs appear." in texts[2]
    assert "Google" in texts[3] and "Layoffs · California" in texts[4]
    assert "lat=52.524" in texts[2] and "city" not in bot.map_link({"city": "Berlin", "at": BERLIN})
