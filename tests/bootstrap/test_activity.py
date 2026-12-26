from contextlib import closing
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.api.bootstrap import create_app
from app.domain import activity
from app.domain.projects import create_project, list_projects
from app.domain.reviews import get_review, record_decision, submit_candidate
from app.domain.settings import get_settings, save_settings
from app.domain.workflows import initialize_workflow


class ActivityTests(unittest.TestCase):
    def setUp(self):
        self.data = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.origin = "http://127.0.0.1:12345"
        self.client = TestClient(create_app(12345, self.data, self.data, "test"), base_url=self.origin)

    def sign_in(self):
        self.assertEqual(self.client.get("/launch?token=test", follow_redirects=False).status_code, 303)

    def candidate(self, project, *, target="Thesis", phase="requirements", preview="A fictional brief"):
        return submit_candidate(
            self.data, project_id=project, target_key=target.lower(), target_label=target,
            phase_key=phase, title="Sample brief", preview=preview, inputs=("Sample input",),
        )

    def decide(self, project, review, key, *, action="approve", feedback=""):
        _, etag = get_review(self.data, project, review)
        return self.client.post(
            f"/v1/reviews/{review}/decisions", json={"action": action, "feedback": feedback},
            headers={"Origin": self.origin, "If-Match": etag, "Idempotency-Key": key},
        )

    def timeline(self, project):
        return self.client.get(f"/v1/projects/{project}/activity").json()["events"]

    def test_f09_upgrade_keeps_records_and_starts_recording(self):
        settings = save_settings(self.data, "dark", False, get_settings(self.data).etag)
        project = create_project(self.data, "orchard", "Orchard", "ongoing")["id"]
        initialize_workflow(self.data, project)
        approved = self.candidate(project)
        self.candidate(project, target="Paper")
        self.candidate(project, target="Paper", phase="sources")
        _, etag = get_review(self.data, project, approved)
        decided = record_decision(self.data, review_id=approved, expected=etag, request_key="k",
                                  action="approve", feedback="")["decision"]
        with closing(sqlite3.connect(self.data / "workspace.sqlite3")) as db, db:
            db.execute("DROP TABLE agent_provider_checks")
            db.execute("DROP TABLE agent_settings")
            db.execute("DROP TABLE agent_restriction_checks")
            db.execute("DROP TABLE project_events")
            db.execute("PRAGMA user_version = 4")

        self.sign_in()
        state = self.client.get(f"/v1/projects/{project}/state").json()
        self.assertEqual(state["workflow"]["state"], "initialized")
        self.assertEqual(state["reviews"], {"awaiting": 2, "ready": 1, "blocked": 1})
        self.assertIsNotNone(state["recording_started_at"])
        self.assertEqual(state["cursor"], 1)
        events = self.timeline(project)
        self.assertEqual([(e["sequence"], e["kind"]) for e in events], [(1, "recording_started")])
        self.assertEqual(events[0]["summary"], "Activity recording began with this upgrade")
        self.assertEqual(get_review(self.data, project, approved)[0]["decision"], decided)
        self.assertEqual(get_settings(self.data), settings)

    def test_each_command_records_one_scoped_event_and_replays_add_none(self):
        self.sign_in()
        headers = {"Origin": self.origin, "Idempotency-Key": "create"}
        body = {"name": "Orchard", "entry_mode": "ongoing"}
        project = self.client.post("/v1/projects", json=body, headers=headers).json()["id"]
        self.assertEqual(self.client.post("/v1/projects", json=body, headers=headers).json()["id"], project)
        for _ in range(2):
            self.client.put(f"/v1/projects/{project}/workflow", headers={"Origin": self.origin})
        other = create_project(self.data, "other", "Other", "question")["id"]
        thesis = self.candidate(project)
        paper = self.candidate(project, target="Paper")
        _, etag = get_review(self.data, project, thesis)
        approval, replay = (self.client.post(
            f"/v1/reviews/{thesis}/decisions", json={"action": "approve", "feedback": ""},
            headers={"Origin": self.origin, "If-Match": etag, "Idempotency-Key": "approve-thesis"},
        ) for _ in range(2))
        self.assertEqual(approval.status_code, 201)
        self.assertEqual(replay.json(), approval.json())
        self.decide(project, paper, "paper", action="request_changes", feedback="Private reviewer note")

        events = self.timeline(project)
        self.assertEqual([e["kind"] for e in events], [
            "changes_requested", "review_approved", "candidate_submitted", "candidate_submitted",
            "workflow_initialized", "project_created",
        ])
        self.assertEqual([e["sequence"] for e in events], [6, 5, 4, 3, 2, 1])
        self.assertEqual(events[1]["summary"], "Sample brief · Thesis · Revision 1 approved")
        self.assertEqual((events[1]["review_id"], events[1]["revision"]), (thesis, 1))
        self.assertTrue(all(e["project_id"] == project for e in events))
        self.assertNotIn("Private reviewer note", json.dumps(events))
        self.assertEqual([e["kind"] for e in self.timeline(other)], ["project_created"])
        state = self.client.get(f"/v1/projects/{project}/state").json()
        self.assertEqual((state["cursor"], state["recording_started_at"]), (6, None))
        self.assertEqual(state["reviews"], {"awaiting": 0, "ready": 0, "blocked": 0})

    def test_failed_event_write_rolls_back_the_command(self):
        with patch("app.domain.projects.record_event", side_effect=sqlite3.OperationalError("disk")):
            with self.assertRaises(sqlite3.OperationalError):
                create_project(self.data, "lost", "Lost", "ongoing")
        self.assertEqual(list_projects(self.data), [])
        project = create_project(self.data, "orchard", "Orchard", "ongoing")["id"]
        initialize_workflow(self.data, project)
        review = self.candidate(project)
        _, etag = get_review(self.data, project, review)
        with patch("app.domain.reviews.record_event", side_effect=sqlite3.OperationalError("disk")):
            with self.assertRaises(sqlite3.OperationalError):
                record_decision(self.data, review_id=review, expected=etag, request_key="k", action="approve", feedback="")
        self.assertIsNone(get_review(self.data, project, review)[0]["decision"])
        self.assertEqual(activity.get_state(self.data, project)["cursor"], 3)

    def test_pages_cursor_replay_and_reset(self):
        project = create_project(self.data, "orchard", "Orchard", "ongoing")["id"]
        initialize_workflow(self.data, project)
        for revision in range(23):
            self.candidate(project, preview=f"Revision {revision}")
        self.sign_in()
        url = f"/v1/projects/{project}/activity"
        first = self.client.get(url).json()
        self.assertEqual([e["sequence"] for e in first["events"]], list(range(25, 5, -1)))
        self.assertEqual(first["next_before"], 6)
        second = self.client.get(url, params={"before": 6}).json()
        self.assertEqual([e["sequence"] for e in second["events"]], [5, 4, 3, 2, 1])
        self.assertIsNone(second["next_before"])
        self.assertEqual(self.client.get(url, params={"before": 0}).status_code, 422)

        self.assertEqual([e["sequence"] for e in activity.events_after(self.data, project, 22)], [23, 24, 25])
        self.assertEqual(activity.events_after(self.data, project, 25), [])
        self.assertIsNone(activity.events_after(self.data, project, 26))
        self.assertIsNone(activity.events_after(self.data, project, -1))
        for cursor in ("26", "-1", "not-a-cursor"):
            with self.subTest(cursor=cursor):
                reset = self.client.get(f"/v1/projects/{project}/events", params={"after": cursor})
                self.assertEqual(reset.headers["content-type"].split(";")[0], "text/event-stream")
                self.assertEqual(reset.text, "event: reset\ndata: {}\n\n")

    def test_session_and_project_scope(self):
        project = create_project(self.data, "orchard", "Orchard", "ongoing")["id"]
        paths = ("state", "activity", "events")
        for path in paths:
            with self.subTest(path=path):
                self.assertEqual(self.client.get(f"/v1/projects/{project}/{path}").status_code, 401)
        self.sign_in()
        for path in paths:
            with self.subTest(path=path):
                self.assertEqual(self.client.get(f"/v1/projects/missing/{path}").status_code, 404)
        self.assertEqual(self.client.get(f"/v1/projects/{project}/state").json()["workflow"],
                         {"state": "not_initialized"})


if __name__ == "__main__":
    unittest.main()
