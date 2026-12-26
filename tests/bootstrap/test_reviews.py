from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
import unittest

from fastapi.testclient import TestClient

from app.api.bootstrap import create_app
from app.domain.projects import create_project
from app.domain.reviews import submit_candidate
from app.domain.workflows import initialize_workflow


class ReviewsTests(unittest.TestCase):
    def setUp(self):
        self.data = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.project = create_project(self.data, "orchard", "Orchard", "ongoing")["id"]
        initialize_workflow(self.data, self.project)
        self.origin = "http://127.0.0.1:12345"
        self.client = TestClient(create_app(12345, self.data, self.data, "test"), base_url=self.origin)
        self.list_url = f"/v1/projects/{self.project}/reviews"

    def sign_in(self):
        self.client.get("/launch?token=test", follow_redirects=False)

    def candidate(self, *, target="Thesis", phase="requirements", preview="A fictional brief"):
        return submit_candidate(
            self.data, project_id=self.project, target_key=target.lower(), target_label=target,
            phase_key=phase, title="Sample review", preview=preview, inputs=("Sample input",),
        )

    def decide(self, review_id, etag, key, *, action="approve", feedback="", origin=None):
        return self.client.post(
            f"/v1/reviews/{review_id}/decisions", json={"action": action, "feedback": feedback},
            headers={"Origin": self.origin if origin is None else origin, "If-Match": etag, "Idempotency-Key": key},
        )

    def detail(self, review_id):
        return self.client.get(f"{self.list_url}/{review_id}")

    def test_upgrade_empty_inbox_and_project_scope(self):
        database = self.data / "workspace.sqlite3"
        with closing(sqlite3.connect(database)) as db, db:
            db.execute("DROP TABLE agent_provider_checks")
            db.execute("DROP TABLE agent_settings")
            db.execute("DROP TABLE agent_restriction_checks")
            db.execute("DROP TABLE project_events")
            db.execute("DROP TABLE review_decisions")
            db.execute("DROP TABLE review_candidates")
            db.execute("DROP TABLE reviews")
            db.execute("PRAGMA user_version = 3")
        self.assertEqual(self.client.get(self.list_url).status_code, 401)
        review = self.candidate()
        self.assertEqual(self.decide(review, "none", "key").status_code, 401)
        self.sign_in()
        other = create_project(self.data, "other", "Other project", "question")["id"]
        self.assertEqual(self.client.get(f"/v1/projects/{other}/reviews").json(), [])
        self.assertEqual(self.client.get(f"/v1/projects/{other}/reviews/{review}").status_code, 404)
        self.assertEqual(self.detail(review).json()["preview"], "A fictional brief")

    def test_exact_revision_stale_decision_and_idempotency(self):
        review = self.candidate()
        self.sign_in()
        old_etag = self.detail(review).headers["etag"]
        self.assertEqual(self.candidate(preview="Revised material"), review)
        before = self.detail(review)
        current = before.headers["etag"]
        self.assertEqual(before.json()["revision"], 2)
        self.assertEqual(self.decide(review, old_etag, "old-rev").status_code, 412)
        self.assertEqual(self.decide(review, current, "origin", origin="https://example.invalid").status_code, 403)
        response = self.decide(review, current, "save", action="request_changes", feedback="Clarify scope.")
        self.assertEqual(response.status_code, 201)
        self.assertEqual(self.detail(review).json()["decision"]["feedback"], "Clarify scope.")
        self.assertNotEqual(self.detail(review).headers["etag"], current)
        self.assertEqual(self.decide(review, current, "other-tab").status_code, 412)
        self.assertEqual(self.candidate(preview="Third revision"), review)
        replay = self.decide(review, current, "save", action="request_changes", feedback="Clarify scope.")
        self.assertEqual(replay.json(), response.json())
        self.assertEqual(self.decide(review, current, "save").status_code, 409)
        self.assertEqual(self.detail(review).json()["status"], "ready")

    def test_concurrent_decisions_check_target_prerequisites(self):
        paper = self.candidate(target="Paper")
        thesis = self.candidate()
        sources = self.candidate(phase="sources")
        self.sign_in()
        self.assertEqual(self.decide(paper, self.detail(paper).headers["etag"], "paper").status_code, 201)
        pending = self.detail(sources)
        self.assertEqual(pending.json()["blocker"], "Requirements approved")
        self.assertEqual(self.decide(sources, pending.headers["etag"], "blocked").status_code, 409)
        etag = self.detail(thesis).headers["etag"]
        self.assertEqual(self.decide(thesis, etag, "blank", action="request_changes", feedback=" ").status_code, 422)

        with ThreadPoolExecutor(max_workers=2) as pool:
            both = [pool.submit(self.decide, thesis, etag, "same-request") for _ in range(2)]
            results = [future.result() for future in both]
        self.assertEqual([response.status_code for response in results], [201, 201])
        self.assertEqual(results[0].json(), results[1].json())
        self.assertIsNone(self.detail(sources).json()["blocker"])
        self.assertEqual(self.decide(sources, pending.headers["etag"], "unblocked").status_code, 201)
        with closing(sqlite3.connect(self.data / "workspace.sqlite3")) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM review_decisions").fetchone(), (3,))

    def test_history_preserves_decisions_and_restricts_project_scope(self):
        review = self.candidate(preview="Original preview")
        history = f"{self.list_url}/{review}/revisions"
        self.assertEqual(self.client.get(history).status_code, 401)
        self.sign_in()
        first_etag = self.detail(review).headers["etag"]
        self.assertEqual(self.decide(review, first_etag, "first-approved").status_code, 201)
        self.candidate(preview="Updated preview")
        self.assertEqual(self.decide(review, first_etag, "stale").status_code, 412)
        latest_etag = self.detail(review).headers["etag"]
        self.assertEqual(self.decide(review, latest_etag, "second-feedback",
                                     action="request_changes", feedback="Clarify the evidence.").status_code, 201)
        self.candidate(preview="Third preview")
        items = self.client.get(history).json()["revisions"]
        self.assertEqual([item["revision"] for item in items], [3, 2, 1])
        self.assertTrue(items[0]["current"])
        self.assertEqual(items[1]["decision"]["feedback"], "Clarify the evidence.")
        self.assertEqual(items[2]["decision"]["action"], "approve")
        self.assertEqual(self.client.get(history + "/1").json()["preview"], "Original preview")
        self.assertEqual(self.client.get(history + "/99").status_code, 404)
        other = create_project(self.data, "other-history", "Other", "ongoing")["id"]
        self.assertEqual(self.client.get(f"/v1/projects/{other}/reviews/{review}/revisions").status_code, 404)
        self.assertEqual(self.client.get(f"/v1/projects/{other}/reviews/{review}/revisions/1").status_code, 404)
