from contextlib import closing
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.api.bootstrap import create_app
from app.launcher import main


class BootstrapTests(unittest.TestCase):
    def test_relaunch_preserves_storage_and_requires_new_session(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            def client(token):
                return TestClient(create_app(12345, root, root / "data", token),
                                  base_url="http://127.0.0.1:12345")

            first = client("first")
            response = first.get("/launch?token=first", follow_redirects=False)
            self.assertIn("HttpOnly", response.headers["set-cookie"])
            self.assertEqual(first.get("/api/health").status_code, 200)
            with closing(sqlite3.connect(root / "data/workspace.sqlite3")) as db, db:
                db.execute("INSERT INTO app_metadata VALUES ('test','preserved')")
            second = client("second")
            second.cookies.update(first.cookies)
            self.assertEqual(second.get("/api/health").status_code, 401)
            second.get("/launch?token=second", follow_redirects=False)
            self.assertEqual(second.get("/api/health").status_code, 200)
            self.assertEqual(second.get("/api/health", headers={"host":"example.invalid"}).status_code, 403)
            with closing(sqlite3.connect(root / "data/workspace.sqlite3")) as db:
                self.assertEqual(db.execute("SELECT value FROM app_metadata WHERE key='test'").fetchone(), ("preserved",))

    def test_missing_frontend_explains_build_command(self):
        with tempfile.TemporaryDirectory() as temp, patch("pathlib.Path.cwd", return_value=Path(temp)), patch("sys.argv", ["researchscribe"]):
            with self.assertRaisesRegex(SystemExit, "npm --prefix web run build"):
                main()
