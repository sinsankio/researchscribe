from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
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
            patch.dict(workflows.DEFINITIONS, {2: (("requirements", "Updated requirements"),)}),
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
