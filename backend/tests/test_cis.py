"""Jobs in Russia, Georgia and Azerbaijan: Russian places and titles, and the readers."""
import json
import os
import sys
from datetime import datetime

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.places import resolve  # noqa: E402
from app.roles import classify  # noqa: E402
from ingestion import cis_fetcher as cis  # noqa: E402
from ingestion.tech_roles import is_tech  # noqa: E402


def test_places_in_cyrillic():
    for text, country in (("Москва", "RU"), ("г. Санкт-Петербург", "RU"), ("Пермь", "RU"), ("Барнаул", "RU"), ("г.Алматы", "KZ"), ("Минск", "BY"),
                          ("Ташкент", "UZ"), ("Київ", "UA"), ("Санкт-Петербург / Москва / Удаленно", "RU")):
        place = resolve(text)
        assert (place.country, place.precision) == (country, "city"), text
    assert resolve("Вся Россия").precision == "country"
    assert resolve("Удаленно") is None


def test_russian_titles():
    for title, role in (("Системный аналитик", "data"), ("Инженер по сопровождению АС", "infra"), ("Старший Java-разработчик", "software"),
                        ("Специалист по информационной безопасности", "security"), ("Инженер нагрузочного тестирования", "qa"), ("Менеджер продукта", "product")):
        assert is_tech(title), title
        assert classify(title)[0] == role, title
    assert classify("Ведущий разработчик")[1] == "senior"
    assert classify("Стажер-разработчик")[1] == "intern"
    for title in ("Менеджер по продажам ИТ-решений", "Инженер-энергетик", "AI-тренер-эксперт по физике", "Финансовый советник", "Бухгалтер", "Водитель",
                  "Инженер по сопровождению инвестиционных проектов"):
        assert not is_tech(title), title


def test_sber():
    job = {"internalId": 7, "title": "Python разработчик", "city": "г Казань", "region": "республика Татарстан", "publicationDate": "2026-12-24T12:30:04.000Z",
           "requirements": "Docker, Kafka", "salary_min": None, "salary_max": 440000}
    event = cis.parse_sber(job)
    assert (event["company"], event["city"], event["country"], event["event_date"]) == ("Sber", "Казань", "RU", datetime(2026, 12, 24, 12, 30, 4))
    assert (event["salary_max"], event["salary_currency"], event["skills"]) == (440000, "RUB", "Docker|Kafka|Python")
    assert cis.parse_sber({**job, "title": "Финансовый советник"}) is None


def test_a_list_that_is_cut_short_is_an_error(monkeypatch):
    class Answer:
        def __init__(self, url):
            self.jobs = [{"internalId": 1, "title": "Python разработчик", "city": "г Москва"}] if "skip=0" in url else []

        def json(self):
            return {"data": {"total": 50, "vacancies": self.jobs}}

    monkeypatch.setattr(cis, "_get", Answer)
    with pytest.raises(RuntimeError, match="50"):
        cis.fetch_sber()


def test_mts_cards():
    card = ('<a href="/vacancy/42" class="vacancy-card" x><div class="vacancy-card__date" x>23 декабря 2026 г.</div>'
            '<div class="vacancy-card__label__item" x>3-6 лет</div><div class="vacancy-card__label__item" x>Москва</div>'
            '<div class="vacancy-card__title" x>Системный аналитик</div><div class="vacancy-card__info__item" x>Удалённо</div></a>')
    assert cis.parse_mts(card) == [("42", "Системный аналитик", "Москва", datetime(2026, 12, 23), "remote")]


def test_kaspersky_data_inside_the_page():
    page = (r'[{\"jobReqId\":\"26144\",\"titles\":[{\"title\":\"Architect (R\u0026D)\",\"locale\":\"en_GB\"}],\"skills\":[{\"code\":\"1\",\"name\":\"Linux\"}],'
            r'\"cities\":[{\"code\":\"2\",\"name\":\"Москва\",\"engName\":\"Moscow\"}]}]')
    assert cis.parse_kaspersky(page) == [("26144", "Architect (R&D)", "Moscow", "Linux")]


def test_huntflow_references():
    data = [["Reactive", 1], {"items": 2}, [3], {"id": 4, "slug": 5, "position": 6, "city": 7, "archived_at": 8}, 11, "qa", "QA инженер", "Тула (удаленная работа)", None]
    event, = cis.parse_huntflow(f'<script id="__NUXT_DATA__" x>{json.dumps(data)}</script>', "cian")
    assert (event["company"], event["city"], event["country"], event["workplace"]) == ("Cian", "Тула", "RU", "remote")
    with pytest.raises(RuntimeError):
        cis.parse_huntflow("<html></html>", "cian")


def test_jobs_ge_rows():
    row = ('<table><tr><td>x</td><td><a href="/en/?view=jobs&id=5" class="vip">QA Engineer</a> NEW</td><td><a href="/en/?view=client&client=a"><img></a></td>'
           '<td><a href="/en/?view=client&client=a"> a1qa </a></td><td >{}</td><td> 23 January </td></tr>')
    now = datetime(2027, 1, 2)
    assert cis.parse_jobs_ge(row.format("23 December"), now) == [("5", "QA Engineer", "a1qa", datetime(2026, 12, 23))]
    assert cis.parse_jobs_ge(row.format("1 January"), now)[0][3] == datetime(2027, 1, 1)


def test_jobsearch_az():
    job = {"@type": "JobPosting", "title": "Kiçik Devops mühəndisi", "datePosted": "2026-12-18", "validThrough": "2027-01-23T23:59:59+04:00",
           "hiringOrganization": {"name": "PASHA Life"}, "jobLocation": {"address": {"addressCountry": "AZ"}}}

    def read(**change):
        return cis.parse_jobsearch(f'<script type="application/ld+json">{json.dumps({**job, **change})}</script>', "https://jobsearch.az/vacancies/a-1", datetime(2026, 12, 25))

    assert (read()["company"], read()["country"], read()["location_precision"]) == ("PASHA Life", "AZ", "country")
    assert read(validThrough="2026-12-01T23:59:59+04:00") is None
    assert read(title="Administrator (idman zalı)") is None
    assert read(title="Sistem administratoru")
    assert cis.worth_reading("unibank-bi-data-analitik-1316") and not cis.worth_reading("gym-administrator-idman-zali-1632")
