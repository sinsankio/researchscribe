from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from app.domain.activity import record_event
from app.domain.storage import workspace_database


class RequestConflict(Exception):
    pass


PROJECT_FIELDS = "id, name, entry_mode, created_at"


def create_project(directory: Path, key: str, name: str, entry_mode: str):
    with workspace_database(directory, write=True) as db:
        previous = db.execute(
            f"SELECT {PROJECT_FIELDS} FROM projects WHERE request_key = ?", (key,)
        ).fetchone()
        if previous:
            if (previous["name"], previous["entry_mode"]) != (name, entry_mode):
                raise RequestConflict
            return dict(previous)

        project = {
            "id": str(uuid4()),
            "name": name,
            "entry_mode": entry_mode,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        db.execute("""
            INSERT INTO projects (id, name, entry_mode, created_at, request_key)
            VALUES (:id, :name, :entry_mode, :created_at, :request_key)
        """, {**project, "request_key": key})
        record_event(db, project["id"], "project_created", "Project created")
        return project


def list_projects(directory: Path):
    with workspace_database(directory) as db:
        return [dict(row) for row in db.execute(
            f"SELECT {PROJECT_FIELDS} FROM projects ORDER BY created_at DESC, id DESC"
        )]


def get_project(directory: Path, project_id: str):
    with workspace_database(directory) as db:
        row = db.execute(f"SELECT {PROJECT_FIELDS} FROM projects WHERE id = ?", (project_id,)).fetchone()
        return dict(row) if row else None
