from datetime import datetime, timezone
from pathlib import Path
import sqlite3

from app.domain.storage import workspace_database


CURRENT_DEFINITION_VERSION = 1

# Keep published definitions available for projects using them.
DEFINITIONS = {
    1: (
        ("requirements", "Set requirements"),
        ("sources", "Select sources"),
        ("research", "Research"),
        ("argument", "Plan the argument"),
        ("draft", "Draft and revise"),
        ("verification", "Verify"),
        ("release", "Release"),
    ),
}


class ProjectNotFound(Exception):
    pass


def _project_workflow(db: sqlite3.Connection, project_id: str):
    row = db.execute("""
        SELECT workflows.definition_version, workflows.initialized_at
        FROM projects
        LEFT JOIN project_workflows AS workflows ON workflows.project_id = projects.id
        WHERE projects.id = ?
    """, (project_id,)).fetchone()
    if row is None:
        raise ProjectNotFound
    return row


def _initialized(project_id: str, version: int, initialized_at: str):
    phases = DEFINITIONS.get(version)
    if phases is None:
        raise sqlite3.DatabaseError("Unsupported workflow definition")
    return {
        "project_id": project_id,
        "state": "initialized",
        "definition_version": version,
        "initialized_at": initialized_at,
        "phases": [{"key": key, "label": label} for key, label in phases],
    }


def get_workflow(directory: Path, project_id: str):
    with workspace_database(directory) as db:
        row = _project_workflow(db, project_id)
        if row["definition_version"] is None:
            return {"project_id": project_id, "state": "not_initialized"}
        return _initialized(project_id, row["definition_version"], row["initialized_at"])


def initialize_workflow(directory: Path, project_id: str):
    with workspace_database(directory, write=True) as db:
        row = _project_workflow(db, project_id)
        if row["definition_version"] is not None:
            return _initialized(project_id, row["definition_version"], row["initialized_at"]), False

        initialized_at = datetime.now(timezone.utc).isoformat()
        db.execute("""
            INSERT INTO project_workflows (project_id, definition_version, initialized_at)
            VALUES (?, ?, ?)
        """, (project_id, CURRENT_DEFINITION_VERSION, initialized_at))
        return _initialized(project_id, CURRENT_DEFINITION_VERSION, initialized_at), True
