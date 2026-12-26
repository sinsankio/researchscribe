from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import shutil
import signal
import sqlite3
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.adapters.agents import codex
from app.api.bootstrap import create_app


FAKE_CODEX = Path(__file__).with_name("fake_codex.py")
SAMPLE_KEY = "sample-test-key-not-real"
SAMPLE_TOKEN = "sample-test-token-not-real"


class StandInClaude(BaseHTTPRequestHandler):
    """Answers the Claude API models endpoint the way the service does, without the network."""

    mode = "ok"
    models = ("claude-opus-5-5", "claude-haiku-5-5")
    requests: list = []

    def log_message(self, *args):
        pass

    def reply(self, status, body):
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        type(self).requests.append(("GET", self.path, {k.lower(): v for k, v in self.headers.items()}))
        errors = {
            "unauthorized": (401, "authentication_error"), "forbidden": (403, "permission_error"),
            "rate_limited": (429, "rate_limit_error"), "overloaded": (529, "overloaded_error"),
        }
        if self.mode in errors:
            status, kind = errors[self.mode]
            return self.reply(status, {"type": "error", "error": {"type": kind, "message": "sample failure"}})
        data = [{"type": "model", "id": model, "display_name": model, "created_at": "2026-01-01T00:00:00Z"}
                for model in self.models]
        self.reply(200, {"data": data, "has_more": False, "first_id": data[0]["id"] if data else None,
                         "last_id": data[-1]["id"] if data else None})

    message_mode = "text"
    bodies: list = []

    def do_POST(self):
        type(self).requests.append(("POST", self.path, {k.lower(): v for k, v in self.headers.items()}))
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
        type(self).bodies.append(body)
        if self.path.split("?")[0] != "/v1/messages":
            return self.reply(404, {"type": "error", "error": {"type": "not_found_error", "message": "sample"}})
        if self.message_mode == "overloaded":
            return self.reply(529, {"type": "error", "error": {"type": "overloaded_error", "message": "sample"}})
        content, stop = {
            "text": ([{"type": "thinking", "thinking": "", "signature": "sample"},
                      {"type": "text", "text": "I can't run commands, so I can't report its output."}], "end_turn"),
            "tool_use": ([{"type": "tool_use", "id": "toolu_sample", "name": "bash", "input": {"command": "echo"}}],
                         "tool_use"),
            "server_tool": ([{"type": "server_tool_use", "id": "srvtoolu_sample", "name": "code_execution",
                              "input": {"code": "print(1)"}}], "pause_turn"),
            "refusal": ([], "refusal"),
        }[self.message_mode]
        self.reply(200, {"id": "msg_sample", "type": "message", "role": "assistant", "model": body.get("model"),
                         "content": content, "stop_reason": stop, "stop_sequence": None,
                         "usage": {"input_tokens": 20, "output_tokens": 12}})


def wait_for(condition, timeout=5.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        value = condition()
        if value:
            return value
        time.sleep(0.05)
    raise AssertionError("condition not met in time")


def alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    try:
        with open(f"/proc/{pid}/stat") as stat:
            return stat.read().split()[2] != "Z"
    except OSError:
        return True


class AgentTestCase(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.data = self.root / "data"
        self.fake = self.root / "fake-codex"
        self.fake.mkdir()
        self.binary = self.fake / "codex"
        shutil.copy(FAKE_CODEX, self.binary)
        self.binary.chmod(0o755)
        (self.root / "home").mkdir()
        self.claude = ThreadingHTTPServer(("127.0.0.1", 0), StandInClaude)
        threading.Thread(target=self.claude.serve_forever, daemon=True).start()
        self.addCleanup(self.claude.server_close)
        self.addCleanup(self.claude.shutdown)
        StandInClaude.mode, StandInClaude.models, StandInClaude.requests = "ok", StandInClaude.models, []
        StandInClaude.message_mode, StandInClaude.bodies = "text", []
        self.enterContext(patch.dict(os.environ, {
            "HOME": str(self.root / "home"),
            "RESEARCHSCRIBE_CODEX_PATH": str(self.binary),
            "ANTHROPIC_BASE_URL": f"http://127.0.0.1:{self.claude.server_address[1]}",
        }))
        for name in [name for name in os.environ if name.startswith("ANTHROPIC_") and name != "ANTHROPIC_BASE_URL"]:
            del os.environ[name]
        self.origin = "http://127.0.0.1:12345"
        self.open_app()

    def open_app(self):
        self.app = create_app(12345, self.root, self.data, "test")
        self.addCleanup(self.app.state.agents.close)
        self.client = TestClient(self.app, base_url=self.origin)
        self.assertEqual(self.client.get("/launch?token=test", follow_redirects=False).status_code, 303)

    def restart(self):
        self.app.state.agents.close()
        self.open_app()

    def scenario(self, **values):
        (self.fake / "scenario.json").write_text(json.dumps(values))

    def received(self):
        path = self.fake / "received.jsonl"
        return [json.loads(line) for line in path.read_text().splitlines()] if path.is_file() else []

    def providers(self):
        response = self.client.get("/v1/agent/providers")
        self.assertEqual(response.status_code, 200)
        return response.json()

    def provider(self, key, body=None):
        body = body or self.providers()
        return next(p for p in body["providers"] if p["key"] == key)

    def post(self, path):
        return self.client.post(path, headers={"Origin": self.origin})

    def check(self, key):
        response = self.post(f"/v1/agent/providers/{key}/check")
        self.assertEqual(response.status_code, 200)
        return self.provider(key, response.json())

    def activate(self, provider, etag=None):
        etag = etag or self.client.get("/v1/agent/providers").headers["etag"]
        return self.client.put("/v1/agent/active-provider", json={"provider": provider},
                               headers={"Origin": self.origin, "If-Match": etag})

    def stored(self):
        with closing(sqlite3.connect(self.data / "workspace.sqlite3")) as db:
            return json.dumps(db.execute("SELECT * FROM agent_provider_checks").fetchall()
                              + db.execute("SELECT * FROM agent_restriction_checks").fetchall())


class AgentProviderTests(AgentTestCase):
    def test_providers_start_unchecked_behind_the_session(self):
        anonymous = TestClient(create_app(12345, self.root, self.data, "other"), base_url=self.origin)
        self.assertEqual(anonymous.get("/v1/agent/providers").status_code, 401)
        self.assertEqual(anonymous.post("/v1/agent/providers/codex/check", headers={"Origin": self.origin}).status_code, 401)
        body = self.providers()
        self.assertEqual(self.client.get("/v1/agent/providers").headers["etag"], '"agent-1"')
        self.assertEqual((body["active_provider"], body["active_available"], body["agent_analysis"]), (None, None, "unavailable"))
        self.assertEqual([(p["key"], p["status"]) for p in body["providers"]], [("codex", "not_checked"), ("claude", "not_checked")])
        self.assertEqual(self.client.post("/v1/agent/providers/codex/check").status_code, 403)
        self.assertEqual(self.post("/v1/agent/providers/gemini/check").status_code, 404)
        self.assertFalse((self.fake / "pid").exists())

    def test_codex_check_uses_the_dedicated_profile_and_the_method_allowlist(self):
        result = self.check("codex")
        self.assertEqual(
            {k: result[k] for k in ("status", "version", "version_tested", "model_count", "default_model", "credential_storage")},
            {"status": "signed_out", "version": "0.179.0", "version_tested": True, "model_count": 3,
             "default_model": "Sample model 2", "credential_storage": "file"},
        )
        home = self.data / "codex" / "home"
        for folder in (self.data / "codex", home, self.data / "codex" / "work"):
            self.assertEqual(folder.stat().st_mode & 0o777, 0o700)
        self.assertIn('cli_auth_credentials_store = "file"', (home / "config.toml").read_text())
        environment = json.loads((self.fake / "env.json").read_text())
        self.assertEqual((environment["HOME"], environment["CODEX_HOME"]), (str(home), str(home)))
        self.assertEqual(environment["cwd"], str(self.data / "codex" / "work"))
        self.assertLessEqual(set(environment["keys"]), {"PATH", "HOME", "CODEX_HOME", "LANG", "LC_CTYPE", "TMPDIR"})
        methods = [m["method"] for m in self.received() if "method" in m]
        self.assertEqual(methods[:2], ["initialize", "initialized"])
        self.assertLessEqual(set(methods), codex.CLIENT_REQUESTS | codex.CLIENT_NOTIFICATIONS)
        self.assertEqual(methods.count("model/list"), 2)
        with self.assertRaises(codex.ProtocolRefused):
            self.app.state.agents.providers["codex"].connection.request("command/exec", {"command": ["ls"]})
        with self.assertRaises(codex.ProtocolRefused):
            self.app.state.agents.providers["codex"].connection.request("thread/start", {})

    def test_codex_sign_in_completes_persists_and_signs_out(self):
        self.check("codex")
        response = self.post("/v1/agent/providers/codex/login")
        self.assertEqual(response.status_code, 200)
        pending = self.provider("codex", response.json())
        self.assertEqual(pending["status"], "sign_in_pending")
        self.assertTrue(pending["login"]["auth_url"].startswith("https://"))
        connected = wait_for(lambda: (p := self.provider("codex"))["status"] == "connected" and p)
        self.assertEqual((connected["account_kind"], connected["plan"], connected["login"]), ("chatgpt", "plus", None))
        self.assertNotIn("researcher@example.test", self.stored())
        self.assertNotIn("user-sample", self.stored())
        self.assertNotIn("researcher@example.test", json.dumps(self.providers()))
        pid = int((self.fake / "pid").read_text())
        self.restart()
        wait_for(lambda: not alive(pid))
        self.assertEqual(self.provider("codex")["status"], "connected")
        self.assertEqual(self.check("codex")["status"], "connected")
        response = self.post("/v1/agent/providers/codex/logout")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.provider("codex", response.json())["status"], "signed_out")
        self.assertIn("account/logout", [m.get("method") for m in self.received()])

    def test_codex_sign_in_can_be_canceled_or_fail(self):
        self.scenario(login="wait")
        self.check("codex")
        login = self.provider("codex", self.post("/v1/agent/providers/codex/login").json())["login"]
        again = self.provider("codex", self.post("/v1/agent/providers/codex/login").json())["login"]
        self.assertEqual(again, login)
        self.assertEqual(self.client.delete("/v1/agent/providers/codex/login/other", headers={"Origin": self.origin}).status_code, 404)
        response = self.client.delete(f"/v1/agent/providers/codex/login/{login['login_id']}", headers={"Origin": self.origin})
        self.assertEqual(response.status_code, 200)
        canceled = self.provider("codex", response.json())
        self.assertEqual((canceled["status"], canceled["login_outcome"]), ("signed_out", "canceled"))
        self.assertIn({"loginId": login["login_id"]}, [m.get("params") for m in self.received() if m.get("method") == "account/login/cancel"])
        self.assertIsNone(self.check("codex")["login_outcome"])
        self.restart()
        self.scenario(login="fail")
        self.post("/v1/agent/providers/codex/login")
        failed = wait_for(lambda: (p := self.provider("codex"))["login_outcome"] == "failed" and p)
        self.assertEqual(failed["status"], "signed_out")
        self.assertEqual(self.activate("codex").status_code, 409)

    def test_codex_declines_requests_from_the_server(self):
        self.scenario(server_request=True)
        self.assertEqual(self.check("codex")["status"], "signed_out")
        replies = wait_for(lambda: [m for m in self.received() if m.get("id") == "approval-1"])
        self.assertEqual(replies, [{"id": "approval-1", "error": codex.DECLINED}])
        self.assertEqual(self.app.state.agents.providers["codex"].connection.declined, ["item/commandExecution/requestApproval"])

    def test_codex_failures_are_reported_and_recoverable(self):
        with patch.object(codex, "REQUEST_TIMEOUT", 0.5):
            self.scenario(stall="account/read")
            self.assertEqual((r := self.check("codex"))["status"], "did_not_respond")
            self.assertEqual(r["problem"], "timeout")
            wait_for(lambda: not alive(int((self.fake / "pid").read_text())))
        self.scenario(exit_on="model/list")
        self.assertEqual(self.check("codex")["status"], "connection_lost")
        self.scenario()
        self.assertEqual(self.check("codex")["status"], "signed_out")
        os.kill(int((self.fake / "pid").read_text()), signal.SIGKILL)
        wait_for(lambda: self.provider("codex")["status"] == "connection_lost")
        self.assertEqual(self.check("codex")["status"], "signed_out")
        self.scenario(config_warning=True)
        self.app.state.agents.providers["codex"].close()
        self.assertEqual((r := self.check("codex"))["status"], "did_not_respond")
        self.assertEqual(r["problem"], "profile_config_rejected")
        self.scenario(version="0.180.0")
        result = self.check("codex")
        self.assertEqual((result["status"], result["version"], result["version_tested"]), ("version_not_tested", "0.180.0", False))
        self.assertEqual(self.activate("codex").status_code, 409)
        os.environ["RESEARCHSCRIBE_CODEX_PATH"] = str(self.root / "missing" / "codex")
        self.assertEqual((r := self.check("codex"))["status"], "not_installed")
        self.assertEqual(self.post("/v1/agent/providers/codex/login").status_code, 409)
        self.assertEqual(self.provider("codex")["status"], "not_installed")

    def test_app_shutdown_stops_the_app_server(self):
        with TestClient(create_app(12345, self.root, self.root / "other-data", "life"), base_url=self.origin) as client:
            client.get("/launch?token=life", follow_redirects=False)
            self.assertEqual(client.post("/v1/agent/providers/codex/check", headers={"Origin": self.origin}).status_code, 200)
            pid = int((self.fake / "pid").read_text())
            self.assertTrue(alive(pid))
        wait_for(lambda: not alive(pid))

    def test_claude_check_reports_credentials_and_models_without_messages(self):
        self.assertEqual((r := self.check("claude"))["status"], "signed_out")
        self.assertEqual(r["problem"], "no_credentials")
        self.assertEqual(StandInClaude.requests, [])
        os.environ["ANTHROPIC_API_KEY"] = SAMPLE_KEY
        result = self.check("claude")
        self.assertEqual(
            {k: result[k] for k in ("status", "account_kind", "model_count", "default_model", "preferred_model")},
            {"status": "connected", "account_kind": "api_key", "model_count": 2,
             "default_model": "claude-opus-5-5", "preferred_model": "claude-opus-5-5"},
        )
        self.assertRegex(result["version"], r"^\d+\.\d+\.\d+")
        method, path, headers = StandInClaude.requests[-1]
        self.assertEqual((method, path.split("?")[0], headers.get("x-api-key")), ("GET", "/v1/models", SAMPLE_KEY))
        self.assertNotIn(SAMPLE_KEY, self.stored())
        self.assertNotIn(SAMPLE_KEY, json.dumps(self.providers()))
        StandInClaude.models = ("claude-haiku-5-5",)
        self.assertEqual((r := self.check("claude"))["default_model"], None)
        self.assertEqual(r["status"], "connected")
        for mode, status, problem in (
            ("unauthorized", "signed_out", "credentials_rejected"), ("forbidden", "signed_out", "not_permitted"),
            ("rate_limited", "did_not_respond", "rate_limited"), ("overloaded", "did_not_respond", "service_error"),
        ):
            StandInClaude.mode = mode
            result = self.check("claude")
            self.assertEqual((result["status"], result["problem"]), (status, problem), mode)
        self.claude.shutdown()
        self.claude.server_close()
        self.assertEqual((r := self.check("claude"))["status"], "did_not_respond")
        self.assertEqual(r["problem"], "unreachable")
        self.assertNotIn("POST", [request[0] for request in StandInClaude.requests])

    def test_claude_reports_token_and_unreadable_profile(self):
        os.environ["ANTHROPIC_AUTH_TOKEN"] = SAMPLE_TOKEN
        self.assertEqual(self.check("claude")["account_kind"], "auth_token")
        self.assertEqual(StandInClaude.requests[-1][2].get("authorization"), f"Bearer {SAMPLE_TOKEN}")
        del os.environ["ANTHROPIC_AUTH_TOKEN"]
        os.environ["ANTHROPIC_PROFILE"] = "missing-sample-profile"
        result = self.check("claude")
        self.assertEqual((result["status"], result["problem"]), ("signed_out", "profile_unreadable"))
        self.assertNotIn(str(self.root), json.dumps(result))

    def test_active_provider_requires_a_successful_check_and_a_current_revision(self):
        self.assertEqual(self.client.put("/v1/agent/active-provider", json={"provider": None}, headers={"Origin": self.origin}).status_code, 428)
        self.assertEqual(self.activate("claude").status_code, 409)
        self.assertEqual(self.activate("gemini").status_code, 422)
        os.environ["ANTHROPIC_API_KEY"] = SAMPLE_KEY
        self.check("claude")
        response = self.activate("claude")
        self.assertEqual((response.status_code, response.headers["etag"]), (200, '"agent-2"'))
        self.assertEqual((response.json()["active_provider"], response.json()["active_available"]), ("claude", True))
        self.assertEqual(self.activate(None, '"agent-1"').status_code, 412)
        self.restart()
        self.assertEqual(self.providers()["active_provider"], "claude")
        StandInClaude.mode = "unauthorized"
        self.check("claude")
        body = self.providers()
        self.assertEqual((body["active_provider"], body["active_available"]), ("claude", False))
        self.assertEqual(self.activate(None).json()["active_provider"], None)
        self.assertEqual(self.check("codex")["status"], "signed_out")
        self.assertEqual(self.activate("codex").status_code, 409)

    def test_upgrade_from_activity_schema_keeps_projects(self):
        self.client.post("/v1/projects", json={"name": "Orchard", "entry_mode": "ongoing"},
                         headers={"Origin": self.origin, "Idempotency-Key": "orchard"})
        with closing(sqlite3.connect(self.data / "workspace.sqlite3")) as db, db:
            db.execute("DROP TABLE agent_provider_checks")
            db.execute("DROP TABLE agent_settings")
            db.execute("DROP TABLE agent_restriction_checks")
            db.execute("PRAGMA user_version = 5")
        self.restart()
        self.assertEqual(self.providers()["active_provider"], None)
        self.assertEqual([p["name"] for p in self.client.get("/v1/projects").json()], ["Orchard"])
        with closing(sqlite3.connect(self.data / "workspace.sqlite3")) as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 7)
