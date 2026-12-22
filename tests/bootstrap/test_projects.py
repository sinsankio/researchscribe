from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
import unittest

from fastapi.testclient import TestClient

from app.api.bootstrap import create_app
from app.domain.storage import SCHEMA_VERSION


class ProjectTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.storage = self.root / "data"
        self.origin = "http://127.0.0.1:12345"
        self.client = TestClient(
            create_app(12345, self.root, self.storage, "test"),
            base_url=self.origin,
        )
        self.payload = {"name": " Orchard ", "entry_mode": "ongoing"}
        self.headers = {"Origin": self.origin, "Idempotency-Key": "create-orchard"}

    def sign_in(self):
        self.assertEqual(self.client.get("/launch?token=test", follow_redirects=False).status_code, 303)

    def save(self, payload=None, headers=None):
        return self.client.post(
            "/v1/projects",
            json=self.payload if payload is None else payload,
            headers=self.headers if headers is None else headers,
        )

    def test_session_origin_and_validation(self):
        self.assertEqual(self.client.get("/v1/projects").status_code, 401)
        self.assertEqual(self.save().status_code, 401)
        self.sign_in()
        self.assertEqual(self.save(headers={"Idempotency-Key": "key"}).status_code, 403)
        self.assertEqual(self.save(headers={**self.headers, "Origin": "https://example.invalid"}).status_code, 403)
        for name in ("   ", "a" * 121):
            self.assertEqual(self.save(payload={**self.payload, "name": name}).status_code, 422)
        self.assertEqual(self.save(payload={"name": "Orchard"}).status_code, 422)
        self.assertEqual(self.client.get("/v1/projects/missing").status_code, 404)
        self.assertEqual(self.client.get("/v1/projects").json(), [])

    def test_upgrades_f01_and_replays_concurrent_saves(self):
        self.storage.mkdir()
        database = self.storage / "workspace.sqlite3"
        with closing(sqlite3.connect(database)) as db, db:
            db.execute("CREATE TABLE app_metadata (key TEXT PRIMARY KEY, value TEXT)")
            db.execute("INSERT INTO app_metadata VALUES ('test', 'preserved')")
        self.sign_in()
        with ThreadPoolExecutor(max_workers=2) as pool:
            first = pool.submit(self.save)
            second = pool.submit(self.save)
            responses = [first.result(), second.result()]
        self.assertEqual([response.status_code for response in responses], [201, 201])
        saved = responses[0].json()
        self.assertEqual(responses[1].json(), saved)
        self.assertEqual(saved["name"], "Orchard")
        self.assertEqual(self.save(payload={**self.payload, "entry_mode": "question"}).status_code, 409)
        self.assertEqual(self.client.get("/v1/projects").json(), [saved])
        self.assertEqual(self.client.get(f"/v1/projects/{saved['id']}").json(), saved)
        with closing(sqlite3.connect(database)) as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone(), (SCHEMA_VERSION,))
            self.assertEqual(db.execute("SELECT value FROM app_metadata WHERE key = 'test'").fetchone(), ("preserved",))

    def test_failed_save_can_be_retried(self):
        self.storage.write_text("blocked")
        self.sign_in()
        self.assertEqual(self.save().status_code, 503)
        self.storage.unlink()
        self.assertEqual(self.save().status_code, 201)
        self.assertEqual(len(self.client.get("/v1/projects").json()), 1)
