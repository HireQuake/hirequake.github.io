"""
Bring stored job ads in line with the present rules.

    python -m ingestion.apply_rules            (run_ingest.py does it before every collection)

A stricter title rule stops an ad from being stored again, so it would be
closed as if the employer had taken it down, and thousands of such closings
look like a hiring freeze. Those ads are deleted instead: they never belonged
here. Employers get their one name, and ads placed only to a state are placed
in their town once it is known.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.canonical import ALIASES  # noqa: E402
from app.database import SessionLocal  # noqa: E402
from app.jobkey import key_of  # noqa: E402
from app.models import AdText, Event  # noqa: E402
from app.places import resolve  # noqa: E402
from ingestion.tech_roles import is_tech  # noqa: E402

# These know the occupation from the source, not from the title.
OWN_RULE = {"jobtech_se", "mpsv_cz", "jobposting_schema", "jobs_ge", "jobsearch_az", "career_site", "demo_seed"}
BATCH = 500


def run(db):
    """(deleted, renamed, moved)"""
    jobs = db.query(Event).filter(Event.kind == "hiring", Event.source_name.notin_(OWN_RULE))
    verdict = {}
    gone = [i for i, title in jobs.with_entities(Event.id, Event.title) if not verdict.setdefault(title, is_tech(title))]
    for i in range(0, len(gone), BATCH):
        for column in (AdText.event_id, Event.id):      # a new ad may get the number of a deleted one
            db.query(column.class_).filter(column.in_(gone[i:i + BATCH])).delete(synchronize_session=False)
    renamed = 0
    for row in db.query(Event).filter(Event.company.in_(list(ALIASES))):
        row.company = ALIASES[row.company]
        if row.kind == "hiring":
            row.job_key = key_of(row)       # the ads of two boards become one job
        renamed += 1
    moved = 0
    for row in jobs.filter(Event.location_precision.in_(("state", "country")), Event.city.isnot(None)):
        place = resolve(row.city)
        if place and place.precision == "city" and place.country == row.country:
            for field, value in place.as_event().items():
                setattr(row, field, value)
            moved += 1
    db.commit()
    return len(gone), renamed, moved


if __name__ == "__main__":
    session = SessionLocal()
    try:
        print("deleted {}, renamed {}, moved {}".format(*run(session)))
    finally:
        session.close()
