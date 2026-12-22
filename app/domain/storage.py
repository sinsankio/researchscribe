from contextlib import closing, contextmanager
from pathlib import Path
import sqlite3


SCHEMA_VERSION = 3


def migrate(db: sqlite3.Connection, version: int):
    if version == 0:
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
    if version < 2:
        db.execute("""
            CREATE TABLE application_settings (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                appearance TEXT NOT NULL CHECK (appearance IN ('system', 'light', 'dark')),
                open_browser INTEGER NOT NULL CHECK (open_browser IN (0, 1)),
                revision INTEGER NOT NULL
            )
        """)
        db.execute("INSERT INTO application_settings VALUES (1, 'system', 1, 1)")
    if version < 3:
        db.execute("""
            CREATE TABLE project_workflows (
                project_id TEXT PRIMARY KEY NOT NULL REFERENCES projects(id),
                definition_version INTEGER NOT NULL,
                initialized_at TEXT NOT NULL
            )
        """)
        db.execute("PRAGMA user_version = 3")


@contextmanager
def workspace_database(directory: Path, *, write: bool = False):
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    with closing(sqlite3.connect(directory / "workspace.sqlite3", timeout=1)) as db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        with db:
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if write or version != SCHEMA_VERSION:
                db.execute("BEGIN IMMEDIATE")
                version = db.execute("PRAGMA user_version").fetchone()[0]
                if version > SCHEMA_VERSION:
                    raise sqlite3.DatabaseError("Unsupported workspace schema")
                migrate(db, version)
            yield db
