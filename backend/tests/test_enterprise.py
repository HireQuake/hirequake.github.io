"""Oracle Recruiting, Eightfold, HRMOS and HERP: the readers, Japanese places and titles."""
import json
import os
import sys
from datetime import datetime, timezone

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import japanese  # noqa: E402
from app.places import resolve  # noqa: E402
from app.roles import classify  # noqa: E402
from ingestion import enterprise_fetcher as ent, japan_fetcher as jp  # noqa: E402
from ingestion.discover_boards import names_in, oracle_name  # noqa: E402
from ingestion.tech_roles import is_tech  # noqa: E402

ORACLE = {"Id": "339052", "Title": "Security Architect", "PostedDate": "2026-12-24", "PrimaryLocation": "BENGALURU, KARNATAKA, India",
          "PrimaryLocationCountry": "IN", "WorkplaceTypeCode": "ORA_HYBRID"}


def test_oracle():
    event, = ent.parse_oracle([ORACLE, {**ORACLE, "Id": "2", "Title": "Daycare Center Lead Teacher"}], "eeho.fa.us2.oraclecloud.com/CX_1")
    assert (event["country"], event["location_precision"], event["workplace"]) == ("IN", "city", "hybrid")
    assert event["event_date"].date().isoformat() == "2026-12-24"
    assert event["source_url"] == "https://eeho.fa.us2.oraclecloud.com/hcmUI/CandidateExperience/en/sites/CX_1/job/339052"


def test_a_list_that_came_incomplete_is_an_error():
    pages = {0: ([{"Id": n} for n in range(200)], 450), 200: ([], 0), 400: ([{"Id": n} for n in range(400, 450)], 450)}
    with pytest.raises(RuntimeError, match="200 of 450"):
        ent._all(pages.get, lambda j: j["Id"], 200, "acme")
    pages[200] = [{"Id": n} for n in range(200, 390)], 450      # ten are counted and not shown
    assert len(ent._all(pages.get, lambda j: j["Id"], 200, "acme")) == 440


def test_eightfold():
    job = {"id": 27, "name": "Staff Data Scientist", "locations": ["Chennai, Tamil Nadu, India"], "standardizedLocations": ["Chennai, TN, IN"],
           "postedTs": 1798070400, "workLocationOption": "onsite"}
    event, = ent.parse_eightfold([job], "paypal/paypal.com")
    assert (event["city"], event["country"], event["workplace"]) == ("Chennai, Tamil Nadu, India", "IN", "onsite")
    assert event["source_url"] == "https://paypal.eightfold.ai/careers/job/27"


def test_eightfold_closed_by_robots(monkeypatch):
    class Closed:
        text = "User-agent: *\nDisallow: /"
    monkeypatch.setattr(ent, "_eightfold", lambda url: Closed)
    with pytest.raises(RuntimeError, match="robots"):
        ent.fetch_eightfold("aexp/aexp.com")


def test_names_of_oracle_sites():
    for title, name in (("Emerson Career Site", "Emerson"), ("T.EN", "T.EN"), ("Cozen O\\'Connor", "Cozen O'Connor"), ("Careers | BXP", "BXP"),
                        ("UL Solutions External", "UL Solutions"), ("Candidate Experience site", ""), ("Page not found", "")):
        assert oracle_name(title, "abcd.fa.us2.oraclecloud.com/CX_1") == name
    assert oracle_name("Candidate Experience site", "edel.fa.us2.oraclecloud.com/CX") == "Fortinet"


def test_addresses_in_the_archive():
    line = 'com,oraclecloud,us2,fa,eeho)/x 2026 {"url": "https://eeho.fa.us2.oraclecloud.com/hcmUI/CandidateExperience/en/sites/CX_1/job/7"}'
    assert names_in(line, "com,oraclecloud,", "oracle") == {"eeho.fa.us2.oraclecloud.com/CX_1"}
    assert not names_in(line.replace("eeho.", "eeho-test."), "com,oraclecloud,", "oracle")
    assert names_in('careers,herp)/v1/acme/4s 2026 {"url": "https://herp.careers/v1/acme/4S"}', "careers,herp)/v1/", "path2") == {"acme"}


def test_japanese_addresses():
    for address, name in (("千葉県松戸市高塚新田563", "Matsudo, Chiba"), ("【本社】東京都港区芝浦3-1-21", "Tokyo"),
                          ("神奈川県川崎市川崎区", "Kawasaki, Kanagawa"), ("大阪府大阪市中央区", "Osaka")):
        assert japanese.locate(address)[0] == name and japanese.locate(address)[3] == "city", address
    assert japanese.locate("北京市朝阳区") is None
    place = resolve("広島県広島市中区")
    assert (place.country, round(place.lat, 1), place.precision) == ("JP", 34.4, "city")


def test_japanese_titles():
    for title, role, level in (("【シニアQAエンジニア】HRプロダクト開発本部_東京", "qa", "senior"), ("社内SE（営業支援システム）", "infra", "mid"),
                               ("UIデザイナー／佐賀", "design", "mid"), ("サイバーセキュリティエンジニア", "security", "mid"), ("【テックリード】国内シェアNo.1製品", "software", "senior")):
        assert is_tech(title), title
        assert classify(title) == (role, level), title
    for title in ("法人営業・ビジネス開発（東京）", "経理・財務職", "障がい者採用（三重）", "ゲームプランナー", "コピーライター"):
        assert not is_tech(title), title


CARD = ('<h1 class="sg-corporate-name"> エイブリック株式会社 求人一覧 </h1><li class="pg-list-cassette jsc"> <a href="https://hrmos.co/pages/ablic/jobs/001"> <h2>回路設計エンジニア</h2>'
        '<ul><li class="sg-tag-location">千葉県松戸市高塚新田563</li> </ul> </a> </li>')


def test_hrmos(monkeypatch):
    assert jp.company_name(CARD) == "エイブリック"
    jobs = jp.cards(CARD)
    assert jobs == [("001", "回路設計エンジニア", "千葉県松戸市高塚新田563")]
    now = datetime(2026, 12, 25)
    assert jp.parse_hrmos(jobs, "ablic", now)[0]["event_date"] is None      # it may have been open for years
    monkeypatch.setattr(jp, "SEEN", {"ablic"})
    event, = jp.parse_hrmos(jobs, "ablic", now)
    assert (event["event_date"], event["city"], event["country"]) == (now, "Matsudo, Chiba", "JP")


def test_herp_reads_an_ad_once(monkeypatch):
    ad = {"@type": "JobPosting", "title": "SRE", "datePosted": "2026-02-20T06:07:13.000Z", "description": "AWS &lt;h3&gt;勤務地&lt;/h3&gt; 東京都品川区大崎1-2 フルリモート"}
    pages = {"https://herp.careers/v1/acme": '<a class="x" href="/v1/acme/abcdefghijkl"><p>SRE</p></a><a href="/v1/acme/abcdefghijkm">法人営業</a>',
             "https://herp.careers/v1/acme/abcdefghijkl": f'<script type="application/ld+json">{json.dumps(ad)}</script>'}
    asked = []

    class Answer:
        def __init__(self, url):
            asked.append(url)
            self.text = pages[url]

    monkeypatch.setattr(jp.boards, "get", Answer)
    monkeypatch.setattr(jp, "KNOWN", {})
    event, = jp.fetch_herp("acme")
    assert (event["city"], event["skills"], event["workplace"]) == ("Tokyo", "AWS", "remote")
    assert event["event_date"] == datetime(2026, 2, 20, 6, 7, 13, tzinfo=timezone.utc)
    jp.fetch_herp("acme")
    assert len(asked) == 3


def test_shops_wards_and_guards_are_not_tech_jobs():
    from ingestion.tech_roles import is_tech
    for title in ("Front End Entry Level", "FRONT END/CASHIER", "QA/Expeditor - Skokie Chili's", "Security Associate - 2nd Shift",
                  "Office Administrator", "Payroll Administrator", "RN Case Manager, HIV Primary Care Support Network",
                  "Fire Alarm & Security Technician", "Insurance Agent — Proven System"):
        assert not is_tech(title), title
    for title in ("Front End Developer", "Database Administrator", "Helpdesk Administrator", "Concierge Security Engineer 2",
                  "Data Loss Prevention Analyst", "Administrador DevOps e SRE - Natal RN", "Network Engineer", "QA Analyst",
                  "Sales Systems Analyst – Salesforce Administrator", "Information Security Associate"):
        assert is_tech(title), title
