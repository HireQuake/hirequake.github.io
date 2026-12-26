"""Places in the wording of office lists, seen on Workday career sites."""
import pytest

from app.places import resolve_office


@pytest.mark.parametrize("text, region, country, precision", [
    ("USA-CA San Jose Innovation Drive", "CA", "US", "city"),
    ("Spring-Texas-United-States-of-America", "TX", "US", "city"),
    ("New-York---New-York", "NY", "US", "city"),
    ("Boise-ID---Main-Site", "ID", "US", "city"),
    ("Colorado Springs Colorado United States of America", "CO", "US", "city"),
    ("IND-Bangalore Electronic City - S1", None, "IN", "city"),
    ("Taichung---Fab-16-Taiwan", None, "TW", "city"),
    ("US-CA-Remote", "CA", "US", "state"),
    ("SGP-Robinson Road SO", None, "SG", "city"),
    # Something else first, and the city right behind its country or state.
    ("Basic-Fit HQ NL Tilburg", None, "NL", "city"),
    ("Client Site - USA - CA - Richmond - 6045 Giant Road", "CA", "US", "city"),
    ("Summerside, PE, Canada", "PE", "CA", "state"),
])
def test_offices(text, region, country, precision):
    place = resolve_office(text)
    assert (place.region, place.country, place.precision) == (region, country, precision)


def test_a_street_is_not_a_state_and_the_unknown_stays_unknown():
    place = resolve_office("DC Washington 820 1st Street NE")
    assert place.region == "DC"
    assert resolve_office("Zielinskiego") is None and resolve_office("") is None
