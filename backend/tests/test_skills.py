"""Technologies read from the text of an ad."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest  # noqa: E402

from app.skills import extract, plain_text  # noqa: E402


@pytest.mark.parametrize("text, expected", [
    ("Experience with Python, Go and Rust", "Go|Python|Rust"),
    ("Services written in Go", "Go"),
    ("Senior Go Developer", "Go"),
    ("Backend Engineer (Go), Payments", "Go"),
    ("Ruby/Rails, Go, or any other", "Go|Rails|Ruby"),
    ("Statistics in R or Python", "Python|R"),
    ("C/C++ on Linux", "C|C++|Linux"),
    ("C# and ASP.NET", ".NET|C#"),
    ("React Native", "React Native"),
    ("React and React Native", "React|React Native"),
    ("Java, not JavaScript", "Java|JavaScript"),
    ("Kafka, Spark and Airflow", "Airflow|Kafka|Spark"),
    ("Node.js, Next.js.", "Next.js|Node.js"),
    ("AWS/GCP", "AWS|Google Cloud"),
    ("CI/CD with GitHub Actions", "CI/CD|GitHub Actions"),
])
def test_named_technologies(text, expected):
    assert extract("", text) == expected


@pytest.mark.parametrize("text", [
    "Go above and beyond. You will own Go-to-market and go live.",
    "Go to our site",
    "Investing in R&D, and R & D",
    "Join us in Spring 2027 and spark joy",
    "Series C funding, C-level",
    "You react to incidents; React quickly to change",
    "Bring unity to the team, act swiftly, a helm of a ship",
    "Scalable, javanese, rusty, excellent",
])
def test_ordinary_words(text):
    assert extract("", text) == ""


def test_html_of_a_job_board():
    # Greenhouse escapes its HTML; list items must not run together.
    assert plain_text("&lt;li&gt;Python&lt;/li&gt;&lt;li&gt;SQL &amp;amp; AWS&lt;/li&gt;").split() == ["Python", ";", "SQL", "&", "AWS", ";"]
    assert extract("Engineer", plain_text("<ul><li>Java</li><li>Go</li></ul>")) == "Go|Java"


@pytest.mark.parametrize("text, skill, there", [
    ("Acme Holdings PLC is an equal opportunity employer", "PLC", False), ("Man Group plc hires in London", "PLC", False),
    ("PLC programming and commissioning", "PLC", True), ("Experience with PLCs", "PLC", True), ("SCADA/PLC systems", "PLC", True),
    ("We build new payment rails for banks", "Rails", False), ("Ruby on Rails", "Rails", True), ("a Rails developer", "Rails", True),
    ("React, Rails, PostgreSQL", "Rails", True),
    ("Cisco IOS, BGP and OSPF", "iOS", False), ("Cisco iOS-XE routers", "iOS", False), ("our iOS app", "iOS", True),
    ("IOS and Android", "iOS", True), ("Senior IOS Developer", "iOS", True),
])
def test_words_that_are_also_something_else(text, skill, there):
    assert (skill in extract("Engineer", text).split("|")) is there
