from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
import sqlite3

from app.domain.activity import record_event
from app.domain.storage import workspace_database


CURRENT_DEFINITION_VERSION = 1

@dataclass(frozen=True)
class Phase:
    key: str
    label: str
    prerequisite: str
    purpose: str
    review: tuple[str, ...]


# Keep published definitions available for projects using them.
DEFINITIONS = {
    1: (
        Phase("requirements", "Set requirements", "Select a document target",
              "Define the document and the requirements it must satisfy.", (
            "Review the research brief, template versions, output format, and rule interpretations.",
            "Review the sample render and resolve conflicts in the source instructions.",
        )),
        Phase("sources", "Select sources", "Requirements approved",
              "Confirm which sources and existing research can support the study.", (
            "Review and approve the source scope.",
            "Confirm the research assessment, including how objectives and questions map to evidence.",
        )),
        Phase("research", "Research", "Sources and assessment approved",
              "Find, screen, and synthesize related work.", (
            "Review the search protocol before broad discovery.",
            "Review the search log, screening decisions, evidence table, coverage limits, and literature review.",
        )),
        Phase("argument", "Plan the argument", "Research package approved",
              "Decide what the evidence supports and how to present the argument.", (
            "Review evidence and gaps against the objectives.",
            "Review the target's claims, exclusions, headings, figures, and order.",
        )),
        Phase("draft", "Draft and revise", "Argument plan approved",
              "Develop the sections and assemble the manuscript.", (
            "Review individual sections and any assembled thesis chapters.",
            "Review the assembled manuscript after the required sections have been approved.",
        )),
        Phase("verification", "Verify", "Assembled manuscript approved",
              "Check the manuscript against the evidence and publication requirements.", (
            "Review the evidence checks, venue requirements, writing findings, and rendered pages.",
            "Review updated checks after any corrections.",
        )),
        Phase("release", "Release", "Verification approved",
              "Prepare the final package for the selected target.", (
            "Review the exact package for the target, including editable sources, final render, bibliography, and supplements.",
        )),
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


def workflow_definition(version: int):
    phases = DEFINITIONS.get(version)
    if phases is None:
        raise sqlite3.DatabaseError("Unsupported workflow definition")
    return phases


def _initialized(project_id: str, version: int, initialized_at: str):
    return {
        "project_id": project_id,
        "state": "initialized",
        "definition_version": version,
        "initialized_at": initialized_at,
        "phases": [{"key": phase.key, "label": phase.label} for phase in workflow_definition(version)],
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
        record_event(db, project_id, "workflow_initialized", "Workflow initialized")
        return _initialized(project_id, CURRENT_DEFINITION_VERSION, initialized_at), True


def phase_blocker(predecessor_key: str | None, target_approvals: frozenset[str] | None):
    """Evaluate a phase against the effective approvals for one selected target."""
    if target_approvals is None:
        return "target_required"
    if predecessor_key is not None and predecessor_key not in target_approvals:
        return "prerequisite_required"
    return None


def get_phases(directory: Path, project_id: str):
    with workspace_database(directory) as db:
        workflow = _project_workflow(db, project_id)
    version = workflow["definition_version"]
    if version is None:
        return {"project_id": project_id, "state": "workflow_required", "phases": []}

    phases = []
    predecessor_key = None
    for phase in workflow_definition(version):
        phases.append({
            "key": phase.key,
            "label": phase.label,
            "prerequisite": phase.prerequisite,
            "purpose": phase.purpose,
            "predecessor_key": predecessor_key,
            "review": phase.review,
            "blocker": phase_blocker(predecessor_key, None),
        })
        predecessor_key = phase.key
    return {
        "project_id": project_id,
        "state": "target_required",
        "definition_version": version,
        "phases": phases,
    }
