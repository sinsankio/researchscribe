from pathlib import Path
import sqlite3
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, StringConstraints

from app.domain import projects


class ProjectInput(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
    entry_mode: Literal["ongoing", "question"]


def project_routes(directory: Path, require_session):
    router = APIRouter(prefix="/v1/projects", dependencies=[Depends(require_session)])

    @router.post("", status_code=201)
    def create(payload: ProjectInput, idempotency_key: Annotated[str, Header(min_length=1, max_length=128)]):
        try:
            return projects.create_project(directory, idempotency_key, payload.name, payload.entry_mode)
        except projects.RequestConflict:
            raise HTTPException(409, "request_conflict") from None
        except (OSError, sqlite3.Error):
            raise HTTPException(503, "storage_unavailable") from None

    @router.get("")
    def list_saved():
        try:
            return projects.list_projects(directory)
        except (OSError, sqlite3.Error):
            raise HTTPException(503, "storage_unavailable") from None

    @router.get("/{project_id}")
    def read(project_id: str):
        try:
            project = projects.get_project(directory, project_id)
        except (OSError, sqlite3.Error):
            raise HTTPException(503, "storage_unavailable") from None
        if project is None:
            raise HTTPException(404, "project_not_found")
        return project

    return router
