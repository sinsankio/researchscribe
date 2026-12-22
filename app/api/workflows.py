from pathlib import Path
import sqlite3

from fastapi import APIRouter, Depends, HTTPException, Response

from app.domain import workflows


def workflow_routes(directory: Path, require_session):
    router = APIRouter(prefix="/v1/projects/{project_id}", dependencies=[Depends(require_session)])

    @router.get("/workflow")
    def read(project_id: str):
        try:
            return workflows.get_workflow(directory, project_id)
        except workflows.ProjectNotFound:
            raise HTTPException(404, "project_not_found") from None
        except (OSError, sqlite3.Error):
            raise HTTPException(503, "storage_unavailable") from None

    @router.put("/workflow")
    def initialize(project_id: str, response: Response):
        try:
            workflow, created = workflows.initialize_workflow(directory, project_id)
        except workflows.ProjectNotFound:
            raise HTTPException(404, "project_not_found") from None
        except (OSError, sqlite3.Error):
            raise HTTPException(503, "storage_unavailable") from None
        response.status_code = 201 if created else 200
        return workflow

    @router.get("/phases")
    def phases(project_id: str):
        try:
            return workflows.get_phases(directory, project_id)
        except workflows.ProjectNotFound:
            raise HTTPException(404, "project_not_found") from None
        except (OSError, sqlite3.Error):
            raise HTTPException(503, "storage_unavailable") from None

    return router
