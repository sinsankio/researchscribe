from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import replace
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.api.bootstrap import create_app
from app.domain import workflows
from app.domain.projects import create_project
from app.domain.settings import get_settings, save_settings


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.data = self.root / "data"
        self.origin = "http://127.0.0.1:12345"
        self.client = TestClient(create_app(12345, self.root, self.data, "test"), base_url=self.origin)
        self.project = create_project(self.data, "orchard", "Orchard", "ongoing")
        self.url = f"/v1/projects/{self.project['id']}/workflow"
        self.headers = {"Origin": self.origin}

    def sign_in(self):
        self.assertEqual(self.client.get("/launch?token=test", follow_redirects=False).status_code, 303)

    def test_session_origin_and_unknown_project(self):
        self.assertEqual(self.client.get(self.url).status_code, 401)
        self.assertEqual(self.client.put(self.url, headers=self.headers).status_code, 401)
        self.sign_in()
        self.assertEqual(self.client.put(self.url).status_code, 403)
        self.assertEqual(self.client.put(self.url, headers={"Origin": "https://example.invalid"}).status_code, 403)
        self.assertEqual(self.client.get("/v1/projects/missing/workflow").status_code, 404)
        self.assertEqual(self.client.put("/v1/projects/missing/workflow", headers=self.headers).status_code, 404)
        self.assertEqual(self.client.get(self.url).json(), {"project_id": self.project["id"], "state": "not_initialized"})

    def test_f05_upgrade_preserves_settings_and_pins_the_saved_definition(self):
        saved = save_settings(self.data, "dark", False, get_settings(self.data).etag)
        database = self.data / "workspace.sqlite3"
        with closing(sqlite3.connect(database)) as db, db:
            db.execute("DROP TABLE agent_provider_checks")
            db.execute("DROP TABLE agent_settings")
            db.execute("DROP TABLE agent_restriction_checks")
            db.execute("DROP TABLE project_events")
            db.execute("DROP TABLE review_decisions")
            db.execute("DROP TABLE review_candidates")
            db.execute("DROP TABLE reviews")
            db.execute("DROP TABLE project_workflows")
            db.execute("PRAGMA user_version = 2")

        self.sign_in()
        self.assertEqual(self.client.get(self.url).json()["state"], "not_initialized")
        self.assertEqual(self.client.get(f"/v1/projects/{self.project['id']}").json(), self.project)
        self.assertEqual(get_settings(self.data), saved)

        first = self.client.put(self.url, headers=self.headers)
        self.assertEqual(first.status_code, 201)
        self.assertEqual(first.json()["definition_version"], 1)
        self.assertEqual([phase["label"] for phase in first.json()["phases"]], [
            "Set requirements", "Select sources", "Research", "Plan the argument",
            "Draft and revise", "Verify", "Release",
        ])

        other = create_project(self.data, "new-project", "New project", "question")
        url = f"/v1/projects/{other['id']}/workflow"
        self.assertEqual(self.client.get(url).json()["state"], "not_initialized")
        with (
            patch.object(workflows, "CURRENT_DEFINITION_VERSION", 2),
            patch.dict(workflows.DEFINITIONS, {2: (replace(workflows.DEFINITIONS[1][0], label="Updated requirements"),)}),
        ):
            self.assertEqual(self.client.put(url, headers=self.headers).json()["definition_version"], 2)
            self.assertEqual(self.client.get(self.url).json(), first.json())
            self.assertEqual(self.client.put(self.url, headers=self.headers).json(), first.json())

    def test_storage_failure_and_concurrent_retries(self):
        self.sign_in()
        original = self.root / "backup"
        self.data.rename(original)
        self.data.write_text("blocked storage")
        self.assertEqual(self.client.put(self.url, headers=self.headers).status_code, 503)
        self.data.unlink()
        original.rename(self.data)
        self.assertEqual(self.client.get(self.url).json()["state"], "not_initialized")

        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(self.client.put, self.url, headers=self.headers) for _ in range(2)]
            responses = [future.result() for future in futures]
        self.assertCountEqual([response.status_code for response in responses], [201, 200])
        self.assertEqual(responses[0].json(), responses[1].json())
        self.assertEqual(self.client.get(self.url).json(), responses[0].json())
        with closing(sqlite3.connect(self.data / "workspace.sqlite3")) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM project_workflows").fetchone(), (1,))
            self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])

    def test_phase_view_reads_pinned_definition_and_prerequisites(self):
        phases_url = self.url.removesuffix("/workflow") + "/phases"
        self.assertEqual(self.client.get(phases_url).status_code, 401)
        self.sign_in()
        self.assertEqual(self.client.get("/v1/projects/missing/phases").status_code, 404)
        before = self.client.get(phases_url).json()
        self.assertEqual(before["state"], "workflow_required")
        self.assertEqual(before["phases"], [])
        self.assertEqual(self.client.get(self.url).json()["state"], "not_initialized")

        initialized = self.client.put(self.url, headers=self.headers).json()
        with patch.object(workflows, "CURRENT_DEFINITION_VERSION", 2):
            view = self.client.get(phases_url).json()
        self.assertEqual(view["definition_version"], initialized["definition_version"])
        self.assertEqual(view["state"], "target_required")
        keys = [phase["key"] for phase in initialized["phases"]]
        self.assertEqual([phase["key"] for phase in view["phases"]], keys)
        self.assertEqual([phase["predecessor_key"] for phase in view["phases"]], [None, *keys[:-1]])
        self.assertTrue(all(phase["blocker"] == "target_required" for phase in view["phases"]))
        self.assertEqual(len(view["phases"][1]["review"]), 2)

    def test_phase_eligibility_uses_only_the_selected_targets_approvals(self):
        target_approvals = {"thesis": frozenset({"requirements"}), "paper": frozenset()}
        self.assertIsNone(workflows.phase_blocker("requirements", target_approvals["thesis"]))
        self.assertEqual(workflows.phase_blocker("requirements", target_approvals["paper"]), "prerequisite_required")
        self.assertEqual(workflows.phase_blocker(None, None), "target_required")
        self.assertIsNone(workflows.phase_blocker(None, target_approvals["paper"]))
