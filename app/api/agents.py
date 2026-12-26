import sqlite3
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Response
from pydantic import BaseModel

from app.domain import agents
from app.domain.agents import AgentService


class ActiveProviderInput(BaseModel):
    provider: Literal["codex", "claude"] | None


def agent_routes(service: AgentService, require_session):
    router = APIRouter(prefix="/v1/agent", dependencies=[Depends(require_session)])

    def respond(response: Response, action):
        try:
            body, etag = action()
        except (OSError, sqlite3.Error):
            raise HTTPException(503, "storage_unavailable") from None
        response.headers["ETag"] = etag
        return body

    def known(provider: str):
        if provider not in agents.PROVIDERS:
            raise HTTPException(404, "provider_not_found")
        return provider

    @router.get("/providers")
    def providers(response: Response):
        return respond(response, service.view)

    @router.post("/providers/{provider}/check")
    def check(provider: str, response: Response):
        key = known(provider)
        return respond(response, lambda: service.check(key))

    @router.post("/providers/{provider}/verify")
    def verify(provider: str, response: Response):
        key = known(provider)
        try:
            return respond(response, lambda: service.verify(key))
        except agents.ProviderNotAvailable:
            raise HTTPException(409, "provider_unavailable") from None

    @router.put("/active-provider")
    def active_provider(
        payload: ActiveProviderInput, response: Response,
        if_match: Annotated[str | None, Header()] = None,
    ):
        if if_match is None:
            raise HTTPException(428, "agent_settings_revision_required")
        try:
            return respond(response, lambda: service.set_active(payload.provider, if_match))
        except agents.AgentSettingsConflict:
            raise HTTPException(412, "agent_settings_changed") from None
        except agents.ProviderNotAvailable:
            raise HTTPException(409, "provider_unavailable") from None

    @router.post("/providers/codex/login")
    def login(response: Response):
        try:
            return respond(response, service.start_login)
        except agents.ProviderUnavailable:
            raise HTTPException(409, "provider_unavailable") from None

    @router.delete("/providers/codex/login/{login_id}")
    def cancel_login(login_id: str, response: Response):
        try:
            return respond(response, lambda: service.cancel_login(login_id))
        except agents.LoginNotFound:
            raise HTTPException(404, "login_not_found") from None

    @router.post("/providers/codex/logout")
    def logout(response: Response):
        try:
            return respond(response, service.logout)
        except agents.ProviderUnavailable:
            raise HTTPException(409, "provider_unavailable") from None

    return router
