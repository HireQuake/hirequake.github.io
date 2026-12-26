"""
Lets only one collection write to a database at a time.

The scheduled one and `start.py` can meet. Both would read the same boards, and
SQLite has one writer. The lock belongs to the process, so it is gone when the
process is, however it ended.
"""
import os
import tempfile
from contextlib import contextmanager
from pathlib import Path


def lock_path(url):
    if url.get_backend_name() == "sqlite" and url.database and url.database != ":memory:":
        return Path(url.database + ".lock")
    return Path(tempfile.gettempdir()) / "hire-quake-collect.lock"


@contextmanager
def alone(path):
    """Yields whether this process is the only one."""
    with open(path, "a+") as file:
        try:
            if os.name == "nt":
                import msvcrt
                file.seek(0)
                msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            yield False
            return
        yield True      # closing the file lets it go
