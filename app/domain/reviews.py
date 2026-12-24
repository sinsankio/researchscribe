from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
from uuid import uuid4

from app.domain import workflows
from app.domain.activity import record_event
from app.domain.storage import workspace_database


class ReviewNotFound(Exception):
    pass


class StaleReview(Exception):
    pass


class DecisionConflict(Exception):
    pass


CURRENT_REVIEWS = """
    SELECT r.id, r.project_id, r.target_key, r.target_label, r.phase_key,
           w.definition_version, c.id AS candidate_id, c.revision, c.title,
           c.preview, c.inputs, d.action, d.feedback, d.reviewer, d.decided_at
    FROM reviews AS r
    JOIN project_workflows AS w ON w.project_id = r.project_id
    JOIN review_candidates AS c ON c.id = (
        SELECT id FROM review_candidates WHERE review_id = r.id ORDER BY revision DESC LIMIT 1
    )
    LEFT JOIN review_decisions AS d ON d.candidate_id = c.id
"""


def _current_review(db, review_id, project_id=None):
    row = db.execute(
        CURRENT_REVIEWS + " WHERE r.id = ? AND (? IS NULL OR r.project_id = ?)",
        (review_id, project_id, project_id),
    ).fetchone()
    if row is None:
        raise ReviewNotFound
    return row


def _etag(row):
    version = "decided" if row["action"] else "pending"
    return f'"review-{row["candidate_id"]}-{version}"'


def _decision(row):
    if row["action"] is None:
        return None
    return {key: row[key] for key in ("action", "feedback", "reviewer", "decided_at")}


def _blocker(db, row):
    if row["action"]:
        return None
    approved = frozenset(r["phase_key"] for r in db.execute(
        CURRENT_REVIEWS + " WHERE r.project_id = ? AND r.target_key = ? AND d.action = 'approve'",
        (row["project_id"], row["target_key"]),
    ))
    predecessor = None
    for phase in workflows.workflow_definition(row["definition_version"]):
        if workflows.phase_blocker(predecessor, approved) is not None:
            return phase.prerequisite
        if phase.key == row["phase_key"]:
            return None
        predecessor = phase.key
    raise sqlite3.DatabaseError("Review phase is unavailable")


def _summary(db, row):
    phases = workflows.workflow_definition(row["definition_version"])
    phase = next((phase for phase in phases if phase.key == row["phase_key"]), None)
    if phase is None:
        raise sqlite3.DatabaseError("Review phase is unavailable")
    return {
        "id": row["id"],
        "target": row["target_label"],
        "phase": phase.label,
        "revision": row["revision"],
        "title": row["title"],
        "status": {"approve": "approved", "request_changes": "changes_requested"}.get(row["action"], "ready"),
        "blocker": _blocker(db, row),
    }


def list_reviews(directory: Path, project_id: str):
    with workspace_database(directory) as db:
        if db.execute("SELECT 1 FROM projects WHERE id = ?", (project_id,)).fetchone() is None:
            raise ReviewNotFound
        rows = db.execute(
            CURRENT_REVIEWS + " WHERE r.project_id = ? ORDER BY d.action IS NOT NULL, c.title, r.id",
            (project_id,),
        )
        return [_summary(db, row) for row in rows]


def get_review(directory: Path, project_id: str, review_id: str):
    with workspace_database(directory) as db:
        row = _current_review(db, review_id, project_id)
        return {
            **_summary(db, row),
            "preview": row["preview"],
            "inputs": json.loads(row["inputs"]),
            "decision": _decision(row),
        }, _etag(row)


REVISION_ROWS = """
    SELECT c.revision, c.title, c.preview, c.inputs, d.action, d.feedback, d.reviewer, d.decided_at
    FROM reviews AS r
    JOIN review_candidates AS c ON c.review_id = r.id
    LEFT JOIN review_decisions AS d ON d.candidate_id = c.id
    WHERE r.project_id = ? AND r.id = ?
"""


def _revision(row, current_revision):
    return {
        "revision": row["revision"], "title": row["title"], "preview": row["preview"],
        "inputs": json.loads(row["inputs"]), "decision": _decision(row),
        "current": row["revision"] == current_revision,
    }


def list_revisions(directory: Path, project_id: str, review_id: str):
    with workspace_database(directory) as db:
        current = _current_review(db, review_id, project_id)
        rows = db.execute(REVISION_ROWS + " ORDER BY c.revision DESC", (project_id, review_id))
        return {
            "target": current["target_label"],
            "phase": _summary(db, current)["phase"],
            "revisions": [_revision(row, current["revision"]) for row in rows],
        }


def get_revision(directory: Path, project_id: str, review_id: str, revision: int):
    with workspace_database(directory) as db:
        current = _current_review(db, review_id, project_id)
        row = db.execute(REVISION_ROWS + " AND c.revision = ?", (project_id, review_id, revision)).fetchone()
        if row is None:
            raise ReviewNotFound
        return _revision(row, current["revision"])


def submit_candidate(
    directory: Path, *, project_id: str, target_key: str, target_label: str,
    phase_key: str, title: str, preview: str, inputs: tuple[str, ...],
):
    """Append a candidate from the trusted workflow service, without recording a decision."""
    with workspace_database(directory, write=True) as db:
        project = db.execute(
            "SELECT definition_version FROM project_workflows WHERE project_id = ?", (project_id,),
        ).fetchone()
        if project is None or phase_key not in {
            phase.key for phase in workflows.workflow_definition(project["definition_version"])
        }:
            raise ValueError("An initialized project and a valid phase are required")
        if not all(value.strip() for value in (target_key, target_label, title, preview)):
            raise ValueError("Target, review title, and preview are required")

        scope = db.execute("""
            SELECT id, target_label FROM reviews WHERE project_id = ? AND target_key = ? AND phase_key = ?
        """, (project_id, target_key, phase_key)).fetchone()
        if scope is None:
            review_id = str(uuid4())
            db.execute("INSERT INTO reviews VALUES (?, ?, ?, ?, ?)",
                       (review_id, project_id, target_key, target_label, phase_key))
            revision = 1
        else:
            if scope["target_label"] != target_label:
                raise ValueError("A review keeps its original target label")
            review_id = scope["id"]
            revision = db.execute(
                "SELECT max(revision) FROM review_candidates WHERE review_id = ?", (review_id,),
            ).fetchone()[0] + 1

        db.execute("""
            INSERT INTO review_candidates (id, review_id, revision, title, preview, inputs)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (str(uuid4()), review_id, revision, title, preview, json.dumps(inputs)))
        record_event(db, project_id, "candidate_submitted", f"{title} · {target_label} · Revision {revision} submitted",
                     target=target_label, review_id=review_id, revision=revision)
        return review_id


def record_decision(
    directory: Path, *, review_id: str, expected: str, request_key: str,
    action: str, feedback: str,
):
    request_digest = sha256(json.dumps([review_id, expected, action, feedback]).encode()).hexdigest()
    with workspace_database(directory, write=True) as db:
        replay = db.execute("""
            SELECT d.*, c.revision FROM review_decisions AS d
            JOIN review_candidates AS c ON c.id = d.candidate_id WHERE d.request_key = ?
        """, (request_key,)).fetchone()
        if replay is not None:
            if replay["request_digest"] != request_digest:
                raise DecisionConflict("idempotency_key_reused")
            return {"revision": replay["revision"], "decision": _decision(replay)}

        row = _current_review(db, review_id)
        if _etag(row) != expected or row["action"]:
            raise StaleReview
        if _blocker(db, row):
            raise DecisionConflict("prerequisite_required")
        decision = {
            "action": action,
            "feedback": feedback,
            "reviewer": "local_researcher",
            "decided_at": datetime.now(timezone.utc).isoformat(),
        }
        db.execute("""
            INSERT INTO review_decisions (
                candidate_id, request_key, request_digest, action, feedback, reviewer, decided_at
            ) VALUES (
                :candidate_id, :request_key, :request_digest, :action, :feedback, :reviewer, :decided_at
            )
        """, {**decision, "candidate_id": row["candidate_id"], "request_key": request_key,
              "request_digest": request_digest})
        approved = action == "approve"
        record_event(
            db, row["project_id"], "review_approved" if approved else "changes_requested",
            f'{row["title"]} · {row["target_label"]} · Revision {row["revision"]} '
            + ("approved" if approved else "changes requested"),
            target=row["target_label"], review_id=row["id"], revision=row["revision"],
        )
        return {"revision": row["revision"], "decision": decision}
