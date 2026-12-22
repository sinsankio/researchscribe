from contextlib import closing, redirect_stdout
from io import StringIO
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.api.bootstrap import create_app
from app.domain.settings import get_settings, save_settings
from app.launcher import main


class SettingsTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.data = self.root / "data"
        self.origin = "http://127.0.0.1:12345"
        self.client = TestClient(create_app(12345, self.root, self.data, "test"), base_url=self.origin)

    def sign_in(self):
        self.assertEqual(self.client.get("/launch?token=test", follow_redirects=False).status_code, 303)

    def test_upgrade_preserves_project_and_loads_defaults(self):
        self.data.mkdir()
        with closing(sqlite3.connect(self.data / "workspace.sqlite3")) as db, db:
            db.executescript("""
                CREATE TABLE app_metadata (key TEXT PRIMARY KEY, value TEXT);
                CREATE TABLE projects (
                    id TEXT PRIMARY KEY, name TEXT, entry_mode TEXT, created_at TEXT, request_key TEXT UNIQUE
                );
                INSERT INTO projects VALUES ('orchard', 'Orchard', 'ongoing', '2026-12-22', 'old');
                PRAGMA user_version = 1;
            """)
        self.sign_in()
        response = self.client.get("/v1/settings")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"appearance": "system", "open_browser": True})
        self.assertEqual(response.headers["etag"], '"settings-1"')
        self.assertEqual(self.client.get("/v1/projects/orchard").json()["name"], "Orchard")

    def test_save_is_authenticated_validated_and_revision_checked(self):
        payload = {"appearance": "dark", "open_browser": False}
        headers = {"Origin": self.origin, "If-Match": '"settings-1"'}
        self.assertEqual(self.client.get("/v1/settings").status_code, 401)
        self.assertEqual(self.client.put("/v1/settings", json=payload, headers=headers).status_code, 401)
        self.sign_in()
        self.assertEqual(self.client.put("/v1/settings", json=payload, headers={"Origin": self.origin}).status_code, 428)
        self.assertEqual(self.client.put("/v1/settings", json=payload, headers={"If-Match": '"settings-1"'}).status_code, 403)
        self.assertEqual(self.client.put("/v1/settings", json={**payload, "open_browser": "false"}, headers=headers).status_code, 422)
        response = self.client.put("/v1/settings", json=payload, headers=headers)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["etag"], '"settings-2"')
        self.assertEqual(response.json(), payload)
        self.assertEqual(self.client.put("/v1/settings", json={**payload, "appearance": "light"}, headers=headers).status_code, 412)
        self.assertEqual(self.client.get("/v1/settings").json(), payload)

    def test_launcher_uses_saved_preference_flag_and_storage_fallback(self):
        build = self.root / "web" / "dist"
        build.mkdir(parents=True)
        (build / "index.html").write_text("<title>ResearchScribe</title>")

        def launches_browser(args):
            output = StringIO()
            with (
                patch("pathlib.Path.cwd", return_value=self.root),
                patch.dict("os.environ", {"RESEARCHSCRIBE_DATA_DIR": str(self.data)}),
                patch("sys.argv", ["researchscribe", *args]),
                patch("app.launcher.uvicorn.Server.run"),
                patch("app.launcher.webbrowser.open", return_value=True) as browser,
                redirect_stdout(output),
            ):
                main()
            self.assertEqual("Open this one-time link" in output.getvalue(), not browser.called)
            return browser.called

        values = get_settings(self.data)
        self.assertTrue(launches_browser([]))
        self.assertFalse(launches_browser(["--no-browser"]))
        save_settings(self.data, "system", False, values.etag)
        self.assertFalse(launches_browser([]))
        self.data = self.root / "blocked"
        self.data.write_text("cannot open as a directory")
        self.assertTrue(launches_browser([]))
