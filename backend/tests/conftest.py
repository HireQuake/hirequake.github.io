"""
No test may touch the database the site uses. One did: its made-up sources
"returns_none" and "returns_counts" were shown to visitors as broken.

Set before anything imports app.database, which reads the address once.
"""
import atexit
import os
import tempfile

_handle, _path = tempfile.mkstemp(prefix="jobmap-tests-", suffix=".db")
os.close(_handle)
os.environ["AD_TEXTS"] = "off"
os.environ["DATABASE_URL"] = "sqlite:///" + _path.replace("\\", "/")

from app import models  # noqa: E402,F401
from app.database import Base, engine  # noqa: E402

Base.metadata.create_all(engine)


@atexit.register
def _remove():
    engine.dispose()
    try:
        os.remove(_path)
    except OSError:
        pass    # Windows keeps it while a connection is open; it is in the temp folder
