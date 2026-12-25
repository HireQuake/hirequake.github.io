"""The app creates missing tables when it starts, sometimes before the migrations run."""
import os
import subprocess
import sys
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("revision", ["b7d21f4c9a10", "c94e02d7a631"])
def test_upgrade_after_the_app_was_started_first(tmp_path, revision):
    env = {**os.environ, "DATABASE_URL": f"sqlite:///{(tmp_path / 'a.db').as_posix()}"}

    def run(*command):
        done = subprocess.run([sys.executable, *command], cwd=BACKEND, env=env, capture_output=True, text=True)
        assert done.returncode == 0, done.stderr[-800:]

    run("-m", "alembic", "upgrade", revision)
    run("-c", "import app.main")
    run("-m", "alembic", "upgrade", "head")
    run("-m", "alembic", "check")
