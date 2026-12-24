from datetime import datetime, timezone
from pathlib import Path
import sqlite3

from app.domain.storage import workspace_database


PAGE_SIZE = 20
EVENT_FIELDS = "project_id, sequence, kind, occurred_at, target_label, review_id, revision, summary"


class ProjectNotFound(Exception):
    pass


def record_event(
    db: sqlite3.Connection, project_id: str, kind: str, summary: str, *,
    target: str | None = None, review_id: str | None = None, revision: int | None = None,
):
    """Append an event inside the caller's write transaction, so it commits with the command."""
    if not db.in_transaction:
        raise sqlite3.ProgrammingError("Events are written inside the command's transaction")
    sequence = db.execute(
        "SELECT coalesce(max(sequence), 0) + 1 FROM project_events WHERE project_id = ?", (project_id,),
    ).fetchone()[0]
    db.execute(f"""
        INSERT INTO project_events ({EVENT_FIELDS}) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """, (project_id, sequence, kind, datetime.now(timezone.utc).isoformat(), target, review_id, revision, summary))


def _event(row):
    return {
        "project_id": row["project_id"], "sequence": row["sequence"], "kind": row["kind"],
        "occurred_at": row["occurred_at"], "target": row["target_label"], "review_id": row["review_id"],
        "revision": row["revision"], "summary": row["summary"],
    }


def _require_project(db, project_id):
    if db.execute("SELECT 1 FROM projects WHERE id = ?", (project_id,)).fetchone() is None:
        raise ProjectNotFound


def _latest(db, project_id):
    return db.execute(
        "SELECT coalesce(max(sequence), 0) FROM project_events WHERE project_id = ?", (project_id,),
    ).fetchone()[0]


def get_state(directory: Path, project_id: str):
    from app.domain import reviews

    with workspace_database(directory) as db:
        if not db.in_transaction:
            db.execute("BEGIN")  # Read the summary and cursor from one snapshot.
        _require_project(db, project_id)
        workflow = db.execute(
            "SELECT initialized_at FROM project_workflows WHERE project_id = ?", (project_id,),
        ).fetchone()
        ready = blocked = 0
        for row in db.execute(reviews.CURRENT_REVIEWS + " WHERE r.project_id = ? AND d.action IS NULL", (project_id,)):
            if reviews._blocker(db, row):
                blocked += 1
            else:
                ready += 1
        started = db.execute("""
            SELECT occurred_at FROM project_events WHERE project_id = ? AND kind = 'recording_started'
        """, (project_id,)).fetchone()
        return {
            "project_id": project_id,
            "workflow": {"state": "initialized", "initialized_at": workflow["initialized_at"]}
            if workflow else {"state": "not_initialized"},
            "reviews": {"awaiting": ready + blocked, "ready": ready, "blocked": blocked},
            "recording_started_at": started["occurred_at"] if started else None,
            "cursor": _latest(db, project_id),
        }


def list_activity(directory: Path, project_id: str, before: int | None = None, limit: int = PAGE_SIZE):
    with workspace_database(directory) as db:
        if not db.in_transaction:
            db.execute("BEGIN")
        _require_project(db, project_id)
        rows = db.execute(f"""
            SELECT {EVENT_FIELDS} FROM project_events
            WHERE project_id = ? AND (? IS NULL OR sequence < ?)
            ORDER BY sequence DESC LIMIT ?
        """, (project_id, before, before, limit + 1)).fetchall()
        events = [_event(row) for row in rows[:limit]]
        return {"events": events, "next_before": events[-1]["sequence"] if len(rows) > limit else None}


def events_after(directory: Path, project_id: str, cursor: int):
    """Return events after the cursor, or None when the cursor cannot be replayed."""
    with workspace_database(directory) as db:
        if not db.in_transaction:
            db.execute("BEGIN")
        _require_project(db, project_id)
        if cursor < 0 or cursor > _latest(db, project_id):
            return None
        return [_event(row) for row in db.execute(f"""
            SELECT {EVENT_FIELDS} FROM project_events
            WHERE project_id = ? AND sequence > ? ORDER BY sequence
        """, (project_id, cursor))]
