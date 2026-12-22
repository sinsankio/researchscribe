from pathlib import Path
import sqlite3
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Response
from pydantic import BaseModel, StrictBool

from app.domain import settings


class SettingsInput(BaseModel):
    appearance: Literal["system", "light", "dark"]
    open_browser: StrictBool


def settings_routes(directory: Path, require_session):
    router = APIRouter(prefix="/v1/settings", dependencies=[Depends(require_session)])

    @router.get("")
    def read(response: Response):
        try:
            saved = settings.get_settings(directory)
        except (OSError, sqlite3.Error):
            raise HTTPException(503, "storage_unavailable") from None
        response.headers["ETag"] = saved.etag
        return {"appearance": saved.appearance, "open_browser": saved.open_browser}

    @router.put("")
    def save(
        payload: SettingsInput, response: Response,
        if_match: Annotated[str | None, Header()] = None,
    ):
        if if_match is None:
            raise HTTPException(428, "settings_revision_required")
        try:
            saved = settings.save_settings(directory, payload.appearance, payload.open_browser, if_match)
        except settings.SettingsConflict:
            raise HTTPException(412, "settings_changed") from None
        except (OSError, sqlite3.Error):
            raise HTTPException(503, "storage_unavailable") from None
        response.headers["ETag"] = saved.etag
        return {"appearance": saved.appearance, "open_browser": saved.open_browser}

    return router
