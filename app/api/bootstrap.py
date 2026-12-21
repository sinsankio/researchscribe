from contextlib import closing
from pathlib import Path
import secrets
import sqlite3

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware


def check_storage(directory: Path):
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    with closing(sqlite3.connect(directory / "workspace.sqlite3", timeout=1)) as db:
        with db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("CREATE TABLE IF NOT EXISTS app_metadata (key TEXT PRIMARY KEY, value TEXT)")


def create_app(port: int, assets: Path, directory: Path, launch_token: str):
    api = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    session = secrets.token_urlsafe(32)
    origin = f"http://127.0.0.1:{port}"
    api.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1"])

    @api.middleware("http")
    async def local_requests(request: Request, call_next):
        if request.headers.get("host") != f"127.0.0.1:{port}" or request.headers.get("origin", origin) != origin:
            return JSONResponse({"code": "invalid_origin"}, status_code=403)
        response = await call_next(request)
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    @api.get("/launch")
    async def launch(token: str = ""):
        nonlocal launch_token
        if not launch_token or not secrets.compare_digest(token.encode(), launch_token.encode()):
            return JSONResponse({"message": "Launch link expired. Restart ResearchScribe for a new link."}, status_code=401)
        launch_token = ""
        response = RedirectResponse("/", status_code=303)
        response.set_cookie("rs_session", session, httponly=True, samesite="strict")
        return response

    @api.get("/api/health")
    def health(request: Request):
        if not secrets.compare_digest(request.cookies.get("rs_session", "").encode(), session.encode()):
            return JSONResponse({"code": "session_required"}, status_code=401)
        try:
            check_storage(directory)
        except (OSError, sqlite3.Error):
            return JSONResponse({"code": "storage_unavailable"}, status_code=503)
        return {"status": "ready", "storage": "ready"}

    api.mount("/", StaticFiles(directory=assets, html=True))
    return api

