from contextlib import closing, contextmanager
from datetime import datetime, timezone
from pathlib import Path
import sqlite3
from uuid import uuid4


class RequestConflict(Exception):
    pass


@contextmanager
def workspace_database(directory: Path, *, write: bool = False):
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    with closing(sqlite3.connect(directory / "workspace.sqlite3", timeout=1)) as db:
        db.row_factory = sqlite3.Row
        with db:
            if write or db.execute("PRAGMA user_version").fetchone()[0] == 0:
                db.execute("BEGIN IMMEDIATE")
                if db.execute("PRAGMA user_version").fetchone()[0] == 0:
                    db.execute("CREATE TABLE IF NOT EXISTS app_metadata (key TEXT PRIMARY KEY, value TEXT)")
                    db.execute("""
                        CREATE TABLE projects (
                            id TEXT PRIMARY KEY,
                            name TEXT NOT NULL,
                            entry_mode TEXT NOT NULL CHECK (entry_mode IN ('ongoing', 'question')),
                            created_at TEXT NOT NULL,
                            request_key TEXT NOT NULL UNIQUE
                        )
                    """)
                    db.execute("PRAGMA user_version = 1")
            yield db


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
