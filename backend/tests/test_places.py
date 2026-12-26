"""Location texts, nearly all copied from real postings, and where they belong."""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.places import resolve  # noqa: E402
from ingestion.tech_roles import is_tech  # noqa: E402


@pytest.mark.parametrize("text,country,region,precision", [
    # Every one of these was drawn in Kansas.
    ("Remote Poland", "PL", None, "country"), ("Remote - India", "IN", None, "country"),
    ("Canada - Remote (ON, AB, BC, or NS Only)", "CA", "ON", "state"), (" -REMOTE, BULGARIA-", "BG", None, "country"),
    ("Remote, Ontario, Canada", "CA", "ON", "state"), ("Cardiff, London or Remote (UK)", "GB", None, "city"),
    ("Remote US", "US", None, "country"), ("Remote (U.S.)", "US", None, "country"),
    # Namesakes.
    ("Romania", "RO", None, "country"), ("Paris, TX", "US", "TX", "city"), ("Cambridge, MA", "US", "MA", "city"),
    ("Birmingham, AL", "US", "AL", "city"), ("San Jose, Costa Rica", "CR", None, "city"), ("Berlin, DE", "DE", None, "city"),
    ("Tbilisi, Georgia", "GE", None, "city"), ("Atlanta, Georgia", "US", "GA", "city"), ("Toronto, ON, CA", "CA", "ON", "city"),
    ("Washington, D.C.", "US", "DC", "city"), ("Woodinville, Washington", "US", "WA", "city"),
    ("Tallinn, Spain (Remote)", "ES", None, "country"), ("Dublin, OH", "US", "OH", "city"),
    # Spellings.
    ("Kraków", "PL", None, "city"), ("München", "DE", None, "city"), ("Bengaluru, in", "IN", None, "city"),
    ("Almaty, KZ", "KZ", None, "city"), ("TLV", "IL", None, "city"), ("Singapore, sg", "SG", None, "city"),
    ("Warszawa, Masovian Voivodeship, Poland", "PL", None, "city"), ("London, Royaume-Uni", "GB", None, "city"),
    ("Monterrey, NL", "MX", None, "city"), ("Recife, PE", "BR", None, "city"), ("NL - Boxmeer", "NL", None, "country"),
    ("Lima, PE", "PE", None, "city"), ("Clarenville, NL, Canada", "CA", "NL", "state"),
    ("NL - Amsterdam", "NL", None, "city"), ("Taipei City", "TW", None, "city"), ("San Francisco Bay Area", "US", "CA", "city"),
    # Several places: the first city.
    ("Remote, US; Seattle, WA", "US", "WA", "city"), ("Doha, Qatar; London, UK", "QA", None, "city"),
    ("Alberta; British Columbia; Toronto", "CA", "ON", "city"),
])
def test_place(text, country, region, precision):
    place = resolve(text)
    assert place and (place.country, place.region, place.precision) == (country, region, precision), place


@pytest.mark.parametrize("text", ["", None, "Remote", "Hybrid or Remote", "EMEA", "Remote - EMEA", "Remote - International",
                                  "Home based - Worldwide", "N/A", "Nowherecity, Atlantis"])
def test_no_place_is_not_guessed(text):
    assert resolve(text) is None


def test_central_us_is_not_a_town_in_louisiana():
    assert resolve("Central - United States").precision == "country"


@pytest.mark.parametrize("title", [
    "Senior Backend Engineer", "Sales Engineer", "ML Researcher", "Data Analyst", "Senior Product Designer, Payroll",
    "Product Manager, Tax", "IT Support Specialist", "SRE", "Entwickler (m/w/d)", "QA Lead", "Security Analyst",
])
def test_tech(title):
    assert is_tech(title)


@pytest.mark.parametrize("title", [
    "Internal Audit Lead, Stablecoins", "Account Executive, Platforms", "Crypto AML Program Manager", "Technical Recruiter, Security",
    "Assistant General Counsel, Credit Cards", "Civil Engineer", "Retail Associate", "Product Marketing Manager, AI", "", None,
])
def test_not_tech(title):
    assert not is_tech(title)


def test_codes_that_look_like_countries():
    from app.places import resolve
    for text, country, precision in (
            ("Powai, Mumbai, MH", "IN", "city"), ("Belo Horizonte, MG", "BR", "city"), ("BRA - MG - BELO HORIZONTE", "BR", "city"),
            ("Santa Clara", "US", "city"), ("Brest", "FR", "city"), ("Minsk", "BY", "city"), ("Lebanon, TN", "US", "city"),
            ("Beirut, Lebanon", "LB", "city"), ("AZ_Mesa_HQ", "US", "city"), ("US-CA-Dublin", "US", "city"),
            ("Dublin", "IE", "city"), ("DC, MD, VA", "US", "city"), ("Moldova", "MD", "country"), ("Oakland, CA Office", "US", "city"),
            ("CA - Canada", "CA", "country"), ("DE-Germany-Remote", "DE", "country"), ("DE_Remote", "DE", "country"),
            ("CO-Colombia-Remote", "CO", "country"), ("Santo Domingo, Dominican Republic", "DO", "city")):
        place = resolve(text)
        assert (place.country, place.precision) == (country, precision), text
    for text in ("Senior AI Engineer_R 140479", "Fullstack Engineer_SR", "MENA"):
        assert resolve(text) is None, text
