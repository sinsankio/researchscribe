from contextlib import asynccontextmanager
from pathlib import Path
import secrets
import sqlite3

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.api.activity import activity_routes
from app.api.agents import agent_routes
from app.api.projects import project_routes
from app.api.reviews import review_routes
from app.api.settings import settings_routes
from app.api.workflows import workflow_routes
from app.domain.agents import AgentService
from app.domain.storage import workspace_database


def create_app(port: int, assets: Path, directory: Path, launch_token: str):
    agents = AgentService(directory)

    @asynccontextmanager
    async def lifespan(_):
        try:
            yield
        finally:
            agents.close()

    api = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
    api.state.agents = agents
    session = secrets.token_urlsafe(32)
    origin = f"http://127.0.0.1:{port}"
    api.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1"])

    @api.middleware("http")
    async def local_requests(request: Request, call_next):
        request_origin = request.headers.get("origin")
        if (
            request.headers.get("host") != f"127.0.0.1:{port}"
            or request_origin not in (None, origin)
            or (request.method not in ("GET", "HEAD", "OPTIONS") and request_origin != origin)
        ):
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

    def has_session(request: Request):
        return secrets.compare_digest(request.cookies.get("rs_session", "").encode(), session.encode())

    def require_session(request: Request):
        if not has_session(request):
            raise HTTPException(401, "session_required")

    @api.get("/api/health")
    def health(request: Request):
        if not has_session(request):
            return JSONResponse({"code": "session_required"}, status_code=401)
        try:
            with workspace_database(directory, write=True):
                pass
        except (OSError, sqlite3.Error):
            return JSONResponse({"code": "storage_unavailable"}, status_code=503)
        return {"status": "ready", "storage": "ready"}

    api.include_router(project_routes(directory, require_session))
    api.include_router(settings_routes(directory, require_session))
    api.include_router(workflow_routes(directory, require_session))
    api.include_router(review_routes(directory, require_session))
    api.include_router(activity_routes(directory, require_session))
    api.include_router(agent_routes(agents, require_session))
    api.mount("/", StaticFiles(directory=assets, html=True))
    return api

