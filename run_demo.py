"""Local TasteAI launcher. Creates a dedicated environment and opens a loopback demo."""
import argparse
import hashlib
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import threading
import time
from urllib.request import ProxyHandler, build_opener
import venv
import webbrowser

ROOT = Path(__file__).resolve().parent
ENV = ROOT / ".tasteai-demo"
REQUIREMENTS = ROOT / "tasteai" / "requirements.txt"


def prepare():
    python = ENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    if not python.exists():
        print("Creating the TasteAI demo environment…", flush=True)
        venv.create(ENV, with_pip=True)
    stamp = ENV / "installed.txt"
    fingerprint = hashlib.sha256(REQUIREMENTS.read_bytes()).hexdigest()
    if not stamp.exists() or stamp.read_text().strip() != fingerprint:
        subprocess.run([str(python), "-m", "pip", "install", "-r", str(REQUIREMENTS)], check=True)
        stamp.write_text(fingerprint)
    return python


def open_when_ready(url):
    opener = build_opener(ProxyHandler({}))
    for _ in range(100):
        try:
            with opener.open(url + "/api/v1/ready", timeout=2):
                webbrowser.open(url)
                return
        except OSError:
            time.sleep(.3)


def serve(args):
    # A demo must never migrate or write to a configured remote database.
    local_db = ROOT / "tasteai" / "data" / "local-demo.db"
    os.environ.update(
        TASTEAI_ENV="development", TASTEAI_AUTO_CREATE_SCHEMA="true",
        TASTEAI_DATABASE_URL="sqlite:///" + local_db.as_posix(),
        TASTEAI_SECRET_KEY=secrets.token_urlsafe(48), TASTEAI_RESTAURANT_PROVIDER="demo",
        TASTEAI_ALLOW_EXTERNAL_OCR="false", TASTEAI_ALLOW_PAID_PLACES_LOOKUPS="false",
        TASTEAI_ALLOW_EXTERNAL_EMBEDDINGS="false", TASTEAI_ALLOW_LLM="false",
        TASTEAI_MENU_PHOTO_REVIEWER_USER_IDS="", TASTEAI_METRICS_USER_IDS="",
    )
    import uvicorn
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", args.port))
        url = "http://127.0.0.1:" + str(sock.getsockname()[1])
        print(f"TasteAI demo at {url} — press Ctrl+C to stop.", flush=True)
        if not args.no_browser:
            threading.Thread(target=open_when_ready, args=(url,), daemon=True).start()
        uvicorn.Server(uvicorn.Config("tasteai.app:app", access_log=False)).run(sockets=[sock])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--installed", action="store_true", help="Use an environment with dependencies already installed")
    args = parser.parse_args()
    if sys.version_info < (3, 10):
        sys.exit("Install Python 3.12 or 3.13 to run this demo.")
    if args.installed:
        serve(args)
    else:
        try:
            sys.exit(subprocess.call([str(prepare()), str(Path(__file__).resolve()), "--installed", *sys.argv[1:]]))
        except KeyboardInterrupt:
            pass
