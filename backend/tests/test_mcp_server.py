"""The MCP server: both generations of the protocol, and answers that do not mislead."""
import io
import json
from datetime import timedelta

import pytest

from app import answers, mcp_server
from app.models import IngestionRun
from app.routers import job_pages
from tests.test_job_pages import _jobs
from tests.test_offices import SF
from tests.test_pages import NOW, _add, site  # noqa: F401

VERSION = "2026-07-28"
META = {"io.modelcontextprotocol/protocolVersion": VERSION, "io.modelcontextprotocol/clientCapabilities": {}}


@pytest.fixture(autouse=True)
def no_cache():
    job_pages._boards.clear()


def _post(web, method, params=None, headers=None, **message):
    body = {"jsonrpc": "2.0", "id": 1, "method": method, **({"params": params} if params is not None else {}), **message}
    return web.post("/mcp", content=json.dumps(body), headers={"Accept": "application/json, text/event-stream", **(headers or {})})


def _modern(web, method, params=None, headers=None, meta=META):
    standard = {"MCP-Protocol-Version": VERSION, "Mcp-Method": method, **({"Mcp-Name": params["name"]} if params and "name" in params else {})}
    return _post(web, method, {**(params or {}), "_meta": meta}, {**standard, **(headers or {})})


def _ask(web, tool, **arguments):
    result = _post(web, "tools/call", {"name": tool, "arguments": arguments}).json()["result"]
    return result["structuredContent"] if not result["isError"] else result["content"][0]["text"]


def test_an_older_assistant_shakes_hands_and_calls(site):  # noqa: F811
    db, web = site
    _jobs(db, 3)
    hello = _post(web, "initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "x", "version": "1"}}).json()["result"]
    assert hello["protocolVersion"] == "2025-06-18" and hello["serverInfo"]["name"] == "pulsemap" and "resultType" not in hello
    assert _post(web, "initialize", {"protocolVersion": "1999-01-01"}).json()["result"]["protocolVersion"] == "2025-11-25"
    done = web.post("/mcp", content='{"jsonrpc":"2.0","method":"notifications/initialized"}')
    assert done.status_code == 202 and not done.content
    assert _post(web, "ping").json()["result"] == {}
    tools = _post(web, "tools/list", headers={"MCP-Protocol-Version": "2025-06-18"}).json()["result"]["tools"]
    assert {t["name"] for t in tools} == set(mcp_server.TOOLS) and all(t["annotations"]["readOnlyHint"] and "answer" not in t for t in tools)
    result = _post(web, "tools/call", {"name": "job_market", "arguments": {}}).json()["result"]
    assert json.loads(result["content"][0]["text"]) == result["structuredContent"] and result["structuredContent"]["open_jobs"] == 3


def test_a_current_assistant_needs_no_handshake(site):  # noqa: F811
    db, web = site
    _jobs(db, 3)
    found = _modern(web, "server/discover").json()["result"]
    assert VERSION in found["supportedVersions"] and found["resultType"] == "complete" and found["cacheScope"] == "public"
    assert found["_meta"]["io.modelcontextprotocol/serverInfo"]["name"] == "pulsemap"
    assert _modern(web, "tools/list").json()["result"]["ttlMs"] > 0
    answer = _modern(web, "tools/call", {"name": "job_market", "arguments": {}})
    assert answer.status_code == 200 and answer.json()["result"]["structuredContent"]["open_jobs"] == 3
    encoded = _modern(web, "tools/call", {"name": "job_market"}, {"Mcp-Name": "=?base64?am9iX21hcmtldA==?="})
    assert encoded.status_code == 200


@pytest.mark.parametrize("change, status, code", [
    (dict(headers={"MCP-Protocol-Version": "2025-11-25"}), 400, -32020), (dict(headers={"Mcp-Method": "tools/list"}), 400, -32020),
    (dict(headers={"Mcp-Name": "search_jobs"}), 400, -32020), (dict(meta={"io.modelcontextprotocol/protocolVersion": VERSION}), 400, -32602),
    (dict(headers={"MCP-Protocol-Version": "1900-01-01"}, meta={**META, "io.modelcontextprotocol/protocolVersion": "1900-01-01"}), 400, -32022),
    (dict(params={"name": "drop_tables"}), 400, -32602), (dict(method="resources/list", params={}), 404, -32601)])
def test_requests_that_contradict_themselves_are_refused(site, change, status, code):  # noqa: F811
    _, web = site
    answer = _modern(web, **{"method": "tools/call", "params": {"name": "job_market"}, **change})
    assert (answer.status_code, answer.json()["error"]["code"], answer.json()["id"]) == (status, code, 1)


@pytest.mark.parametrize("body, status, code", [
    ("{", 400, -32700), ("[]", 400, -32600), ('{"jsonrpc":"2.0","id":null,"method":"ping"}', 400, -32600),
    ('{"jsonrpc":"2.0","id":1,"method":"ping","params":[1]}', 400, -32602), ("[" * 30000, 400, -32700)])
def test_broken_messages(site, body, status, code):  # noqa: F811
    _, web = site
    answer = web.post("/mcp", content=body)
    assert (answer.status_code, answer.json()["error"]["code"]) == (status, code)


def test_limits_of_the_address(site, monkeypatch):  # noqa: F811
    _, web = site
    assert web.get("/mcp").status_code == 405 and web.delete("/mcp").status_code == 405
    assert web.post("/mcp", content="x" * 70_000).status_code == 413
    monkeypatch.setenv("ALLOWED_ORIGINS", "https://claude.ai")
    assert _post(web, "ping", headers={"Origin": "https://evil.example"}).status_code == 403
    assert _post(web, "ping", headers={"Origin": "https://claude.ai"}).status_code == 200


def test_a_failure_does_not_show_its_details(site, monkeypatch):  # noqa: F811
    _, web = site
    monkeypatch.setitem(mcp_server.TOOLS["job_market"], "answer", lambda db: 1 / 0)
    answer = _post(web, "tools/call", {"name": "job_market"})
    assert answer.json()["error"]["code"] == -32603 and "division" not in answer.text


def test_company_by_city_with_its_layoffs(site):  # noqa: F811
    db, web = site
    _jobs(db, 4, company="Acme", title="Senior Data Engineer", **SF)
    _jobs(db, 2, name="b", company="Acme")
    _add(db, company="Acme Corporation", headcount=70, **SF), _add(db, company="Acme SNA3", headcount=5, **SF)
    _add(db, company="Acme Bakery", headcount=900, **SF)
    db.add(IngestionRun(source_name="ashby", started_at=NOW, finished_at=NOW, status="ok"))
    db.commit()
    found = _ask(web, "company_overview", company="acme inc.")
    assert found["company"] == "Acme" and found["open_jobs"] == 6 and found["names_counted"] == ["Acme", "Acme Corporation", "Acme SNA3"]
    assert found["similar_names_not_counted"] == ["Acme Bakery"] and found["layoffs_all_years"]["people"] == 75
    first = found["cities"][0]
    assert (first["city"], first["open_jobs"], first["people_in_layoff_notices_two_years"]) == ("San Francisco", 4, 75)
    assert first["roles"][0]["by_level"] == {"senior": 4}
    assert found["data_collected"] and "Google" in found["coverage"] and found["page"].endswith("/company/acme/")


def test_what_is_not_known_is_said_and_not_guessed(site):  # noqa: F811
    db, web = site
    _jobs(db, 3)
    assert "may still be hiring" in _ask(web, "company_overview", company="Google")
    assert "Unknown country: Atlantis" in _ask(web, "search_layoffs", country="Atlantis")
    assert "Unknown city" in _ask(web, "city_overview", city="Xyzzy")
    assert "not among the skills" in _ask(web, "search_jobs", skill="Telepathy")
    assert "must be one of" in _ask(web, "search_jobs", role="boss")
    assert "Unknown argument" in _ask(web, "job_market", sql="x") and "company is required" in _ask(web, "company_overview")
    assert "from 1 to 50" in _ask(web, "search_jobs", limit=1000) and "type integer" in _ask(web, "search_jobs", limit=True)


def test_filters(site):  # noqa: F811
    db, web = site
    _jobs(db, 3, title="Senior Go Developer", workplace="onsite")
    _jobs(db, 2, name="ml", title="Machine Learning Engineer", skills="Python", **SF)
    assert _ask(web, "search_jobs", city="Berlin", level="senior")["jobs_found"] == 3
    assert _ask(web, "search_jobs", country="US", skill="python")["jobs_found"] == 2
    assert _ask(web, "job_market", remote=False)["open_jobs"] == 3 and _ask(web, "search_jobs", words="go developer")["jobs_found"] == 3
    assert _ask(web, "search_jobs", role="ai", limit=1)["shown_newest_first"][0]["url"] == "https://jobs.example/1"
    assert _ask(web, "city_overview", city="San Francisco")["companies_hiring"] == 2


def test_layoffs_by_state_and_time(site):  # noqa: F811
    db, web = site
    _add(db), _add(db, region="CA", headcount=None), _add(db, event_date=NOW - timedelta(days=500))
    found = _ask(web, "search_layoffs", state="Texas")
    assert (found["notices"], found["people"]) == (1, 120) and found["newest"][0]["source"].startswith("https://data.texas.gov")
    assert _ask(web, "search_layoffs", state="CA")["without_a_number"] == 1
    assert _ask(web, "search_layoffs", days=1000)["notices"] == 3


def test_a_local_process_answers_line_by_line(site, monkeypatch):  # noqa: F811
    db, _ = site
    monkeypatch.setattr(mcp_server, "SessionLocal", lambda: _Kept(db))
    out = io.StringIO()
    mcp_server.main(['{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-11-25"}}\n', "\n",
                     '{"jsonrpc":"2.0","method":"notifications/initialized"}\n',
                     json.dumps({"jsonrpc": "2.0", "id": "a", "method": "tools/list", "params": {"_meta": META}}) + "\n"], out)
    replies = [json.loads(line) for line in out.getvalue().splitlines()]
    assert [r["id"] for r in replies] == [1, "a"] and replies[1]["result"]["resultType"] == "complete"


class _Kept:
    def __init__(self, db):
        self.db = db

    def __enter__(self):
        return self.db

    def __exit__(self, *_):
        pass


@pytest.mark.parametrize("notice, employer", [("Google (MP1)", "google"), ("Google -1160", "google"), ("Amazon LAX10", "amazon"),
                                              ("Phillips 66", "phillips 66"), ("3M", "3m"), ("Coca-Cola", "coca cola"), ("The Gap, Inc.", "the gap")])
def test_sites_of_an_employer(notice, employer):
    assert answers._employer(notice) == employer
