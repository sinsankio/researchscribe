from contextlib import closing, contextmanager
from datetime import datetime, timezone
from pathlib import Path
import sqlite3


SCHEMA_VERSION = 7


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
    if version < 4:
        db.execute("""
            CREATE TABLE reviews (
                id TEXT PRIMARY KEY NOT NULL,
                project_id TEXT NOT NULL REFERENCES project_workflows(project_id),
                target_key TEXT NOT NULL,
                target_label TEXT NOT NULL,
                phase_key TEXT NOT NULL,
                UNIQUE (project_id, target_key, phase_key)
            )
        """)
        db.execute("""
            CREATE TABLE review_candidates (
                id TEXT PRIMARY KEY NOT NULL,
                review_id TEXT NOT NULL REFERENCES reviews(id),
                revision INTEGER NOT NULL CHECK (revision > 0),
                title TEXT NOT NULL,
                preview TEXT NOT NULL,
                inputs TEXT NOT NULL,
                UNIQUE (review_id, revision)
            )
        """)
        db.execute("""
            CREATE TABLE review_decisions (
                candidate_id TEXT PRIMARY KEY NOT NULL REFERENCES review_candidates(id),
                request_key TEXT NOT NULL UNIQUE,
                request_digest TEXT NOT NULL,
                action TEXT NOT NULL CHECK (action IN ('approve', 'request_changes')),
                feedback TEXT NOT NULL CHECK (action = 'approve' OR length(trim(feedback)) > 0),
                reviewer TEXT NOT NULL,
                decided_at TEXT NOT NULL
            )
        """)
    if version < 5:
        db.execute("""
            CREATE TABLE project_events (
                project_id TEXT NOT NULL REFERENCES projects(id),
                sequence INTEGER NOT NULL CHECK (sequence > 0),
                kind TEXT NOT NULL CHECK (kind IN (
                    'recording_started', 'project_created', 'workflow_initialized',
                    'candidate_submitted', 'review_approved', 'changes_requested'
                )),
                occurred_at TEXT NOT NULL,
                target_label TEXT,
                review_id TEXT,
                revision INTEGER,
                summary TEXT NOT NULL,
                PRIMARY KEY (project_id, sequence)
            )
        """)
        # Projects saved before activity recording keep their records; their timeline starts here.
        db.execute("""
            INSERT INTO project_events (project_id, sequence, kind, occurred_at, summary)
            SELECT id, 1, 'recording_started', ?, 'Activity recording began with this upgrade' FROM projects
        """, (datetime.now(timezone.utc).isoformat(),))
    if version < 6:
        db.execute("""
            CREATE TABLE agent_settings (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                active_provider TEXT CHECK (active_provider IN ('codex', 'claude')),
                revision INTEGER NOT NULL
            )
        """)
        db.execute("INSERT INTO agent_settings VALUES (1, NULL, 1)")
        db.execute("""
            CREATE TABLE agent_provider_checks (
                provider TEXT PRIMARY KEY NOT NULL CHECK (provider IN ('codex', 'claude')),
                status TEXT NOT NULL CHECK (status IN (
                    'connected', 'signed_out', 'not_installed', 'version_not_tested', 'did_not_respond', 'connection_lost'
                )),
                problem TEXT,
                version TEXT,
                account_kind TEXT,
                plan TEXT,
                model_count INTEGER,
                default_model TEXT,
                checked_at TEXT NOT NULL
            )
        """)
    if version < 7:
        # One verification per provider. Only check names, results and counts are kept:
        # no prompt, model output, account detail or credential.
        db.execute("""
            CREATE TABLE agent_restriction_checks (
                provider TEXT PRIMARY KEY NOT NULL CHECK (provider IN ('codex', 'claude')),
                status TEXT NOT NULL CHECK (status IN ('verified', 'failed')),
                failed_check TEXT,
                proof_failure TEXT,
                checks TEXT NOT NULL,
                attempted INTEGER NOT NULL CHECK (attempted IN (0, 1)),
                attempts_blocked INTEGER NOT NULL CHECK (attempts_blocked >= 0),
                fingerprint TEXT,
                verified_at TEXT NOT NULL
            )
        """)
    if version < SCHEMA_VERSION:
        db.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")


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
