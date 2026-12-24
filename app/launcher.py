import argparse
import os
from pathlib import Path
import secrets
import socket
import sqlite3
import sys
import webbrowser

import uvicorn

from app.api.bootstrap import create_app
from app.domain.settings import get_settings


def should_open_browser(directory: Path):
    try:
        return get_settings(directory).open_browser
    except (OSError, sqlite3.Error):
        return True


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--no-browser", action="store_true", help="Print the one-time link instead of opening the browser")
    options = parser.parse_args()
    assets = Path.cwd() / "web/dist"
    if not (assets / "index.html").is_file():
        sys.exit("From the repository root run npm --prefix web ci && npm --prefix web run build, then relaunch.")
    storage = Path(os.environ.get("RESEARCHSCRIBE_DATA_DIR") or Path.home() / ".local/share/researchscribe")
    token = secrets.token_urlsafe(32)
    with socket.socket() as listener:
        try:
            listener.bind(("127.0.0.1", 0))
            listener.listen()
        except OSError:
            sys.exit("Cannot open a local port. Allow loopback access and retry.")
        port = listener.getsockname()[1]
        app = create_app(port, assets, storage, token)
        url = f"http://127.0.0.1:{port}/launch?token={token}"
        print(f"Local workspace: http://127.0.0.1:{port}", flush=True)
        try:
            opened = not options.no_browser and should_open_browser(storage) and webbrowser.open(url)
        except (OSError, webbrowser.Error):
            opened = False
        if not opened:
            print(f"Open this one-time link in your browser: {url}", flush=True)
        uvicorn.Server(uvicorn.Config(app, access_log=False, proxy_headers=False, timeout_graceful_shutdown=1)).run(sockets=[listener])

