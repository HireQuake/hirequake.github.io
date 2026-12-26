"""
Run the whole product on this computer, without Docker:

    python start.py                the map at http://localhost:8000, new data every 6 hours
    python start.py --no-collect   only the map, with the data already stored

To collect also while it is closed, see collector.py.

Updates the database schema, builds the map if its source changed, then runs
the server and the collector together. Ctrl+C stops both.
"""
import argparse
import os
import shutil
import subprocess
import sys
import threading
import time
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BACKEND, FRONTEND = ROOT / "backend", ROOT / "frontend"


def newest(folder):
    return max((p.stat().st_mtime for p in folder.rglob("*") if p.is_file()), default=0)


def build_frontend():
    index = FRONTEND / "dist" / "index.html"
    if index.is_file() and index.stat().st_mtime >= max(
            newest(FRONTEND / "src"), (FRONTEND / "index.html").stat().st_mtime):
        return
    npm = shutil.which("npm")
    if not npm:
        if index.is_file():
            print("npm not found: showing the map as it was last built.")
            return
        sys.exit("Node.js is needed to build the map: https://nodejs.org")
    print("Building the map...")
    if not (FRONTEND / "node_modules" / "vite").is_dir():
        subprocess.run([npm, "ci"], cwd=FRONTEND, check=True)
    subprocess.run([npm, "run", "build"], cwd=FRONTEND, check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--no-collect", action="store_true", help="do not download new data")
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()

    try:
        import alembic, fastapi, pandas, uvicorn  # noqa: F401, E401
    except ImportError as missing:
        sys.exit(f"{missing.name} is not installed. Run: pip install -r backend/requirements.txt")

    env = {**os.environ, "PYTHONUNBUFFERED": "1", "PYTHONUTF8": "1"}
    env.setdefault("SITE_URL", f"http://localhost:{args.port}")
    build_frontend()
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=BACKEND, env=env, check=True)

    server = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app", "--port", str(args.port),
                               "--log-level", "warning"], cwd=BACKEND, env=env)
    running = [server]
    if not args.no_collect:
        running.append(subprocess.Popen(
            [sys.executable, "run_ingest.py", "--loop", "--interval", "21600", "--every", "5", "--no-demo", "--live", "--ats", "--workday", "--warn-states",
             "--europe", "--national", "--jobpostings"], cwd=BACKEND, env=env))
    print(f"\n  Hire Quake: http://localhost:{args.port}   (Ctrl+C to stop)\n", flush=True)
    if not args.no_browser:
        threading.Timer(2, webbrowser.open, [f"http://localhost:{args.port}"]).start()
    try:
        while server.poll() is None:
            time.sleep(0.5)
        sys.exit("The server stopped, see the message above.")
    except KeyboardInterrupt:
        pass
    finally:
        for process in running:
            if process.poll() is None:
                process.terminate()


if __name__ == "__main__":
    main()
