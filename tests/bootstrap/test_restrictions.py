from contextlib import closing
import json
import os
from pathlib import Path
import signal
import socket
import sqlite3
import threading
import time
import unittest
from unittest.mock import patch

from app.adapters.agents import claude, codex, landlock
from app.adapters.agents.codex import CodexProvider

from landlock_support import stand_in_policy
from test_agents import SAMPLE_KEY, AgentTestCase, StandInClaude, alive, wait_for


LANDLOCK = landlock.supported()
SHIPPED_POLICY = CodexProvider.restriction_policy
NEEDS_LANDLOCK = unittest.skipUnless(LANDLOCK, "this kernel has no Landlock ABI 4, so the kernel boundary cannot be exercised")


class RestrictionTestCase(AgentTestCase):
    def verify(self, key, expected=200):
        response = self.post(f"/v1/agent/providers/{key}/verify")
        self.assertEqual(response.status_code, expected, response.text)
        return response.json()

    def restrictions(self, key, body=None):
        return self.provider(key, body)["restrictions"]

    def sign_in_codex(self):
        self.check("codex")
        self.post("/v1/agent/providers/codex/login")
        wait_for(lambda: self.provider("codex")["status"] == "connected")

    def methods(self):
        return [m.get("method") for m in self.received() if "method" in m]

    def fresh_codex(self):
        self.app.state.agents.providers["codex"].close()


class FailClosedTests(RestrictionTestCase):
    def test_new_workspace_reads_not_verified_and_analysis_unavailable(self):
        body = self.providers()
        self.assertEqual((body["agent_analysis"], body["agent_analysis_reason"]), ("unavailable", "no_active_provider"))
        for key in ("codex", "claude"):
            restrictions = self.restrictions(key, body)
            self.assertEqual((restrictions["status"], restrictions["applies"], restrictions["checks"]["proof"]),
                             ("not_verified", False, "not_run"))
        self.assertEqual(self.verify("claude", 409)["detail"], "provider_unavailable")
        self.assertEqual(self.verify("codex", 409)["detail"], "provider_unavailable")
        self.assertEqual(self.post("/v1/agent/providers/gemini/verify").status_code, 404)
        self.assertEqual(self.client.post("/v1/agent/providers/claude/verify").status_code, 403)
        os.environ["ANTHROPIC_API_KEY"] = SAMPLE_KEY
        self.check("claude")
        body = self.activate("claude").json()
        self.assertEqual((body["agent_analysis"], body["agent_analysis_reason"]), ("unavailable", "restrictions_not_verified"))
        self.assertEqual(StandInClaude.bodies, [])

    def test_codex_installs_that_cannot_be_restricted_fail_without_a_turn(self):
        # The stand-in is a Python script, so the shipped policy refuses to restrict it.
        self.sign_in_codex()
        restrictions = self.restrictions("codex")
        expected = "unsupported_install" if LANDLOCK else "unsupported_system"
        self.assertEqual(restrictions["os_policy"], expected)
        self.assertEqual(restrictions["checks"]["launches"], "failed")
        self.assertEqual(restrictions["checks"]["profile"], "passed")
        self.assertFalse(self.app.state.agents.providers["codex"].connection.turns_allowed)
        body = self.verify("codex")
        restrictions = self.restrictions("codex", body)
        self.assertEqual((restrictions["status"], restrictions["failed_check"], restrictions["proof_failure"]),
                         ("failed", "launches", "static_checks_failed"))
        self.assertNotIn("thread/start", self.methods())
        self.assertEqual(self.provider("codex", body)["status"], "connected")
        self.assertEqual(self.activate("codex").json()["agent_analysis_reason"], "restrictions_failed")

    def test_profile_turns_execution_features_off_and_is_checked_at_start(self):
        self.check("codex")
        config = (self.data / "codex" / "home" / "config.toml").read_text()
        for line in ('sandbox_mode = "read-only"', 'web_search = "disabled"', "[agents]\nenabled = false",
                     "shell_tool = false", "apps = false", "plugins = false", "hooks = false"):
            self.assertIn(line, config)
        self.assertNotIn("multi_agent", config)
        self.assertTrue({"experimentalFeature/list", "config/read", "mcpServerStatus/list"} <= set(self.methods()))
        for scenario, problem in (({"extra_feature": "code_mode_host"}, "unexpected_feature"),
                                  ({"ignore_config": True}, "config_not_applied"),
                                  ({"mcp_servers": ["sample-server"]}, "mcp_configured")):
            self.scenario(**scenario)
            self.fresh_codex()
            self.check("codex")
            restrictions = self.restrictions("codex")
            self.assertEqual((restrictions["checks"]["profile"], restrictions["profile_problem"]), ("failed", problem))
        self.assertEqual(self.restrictions("codex")["unexpected_features"], [])
        self.scenario(extra_feature="code_mode_host")
        self.fresh_codex()
        self.check("codex")
        self.assertEqual(self.restrictions("codex")["unexpected_features"], ["code_mode_host"])

    def test_unsupported_systems_keep_connection_checks_but_fail_closed(self):
        with patch.object(landlock, "supported", return_value=False):
            body = self.providers()
            self.assertEqual(self.restrictions("codex", body)["os_policy"], "unsupported_system")
            self.sign_in_codex()
            restrictions = self.restrictions("codex")
            self.assertEqual((restrictions["os_policy"], restrictions["checks"]["launches"], restrictions["checks"]["network"]),
                             ("unsupported_system", "failed", "failed"))
            body = self.verify("codex")
            restrictions = self.restrictions("codex", body)
            self.assertEqual((restrictions["status"], restrictions["failed_check"]), ("failed", "launches"))
            self.assertNotIn("thread/start", self.methods())
            self.assertEqual(self.activate("codex").json()["agent_analysis"], "unavailable")
            response = self.post("/v1/agent/providers/codex/logout")
            self.assertEqual(self.provider("codex", response.json())["status"], "signed_out")

    def test_turn_methods_are_refused_until_the_connection_is_cleared(self):
        self.assertTrue(codex.protocol_self_test())
        self.check("codex")
        connection = self.app.state.agents.providers["codex"].connection
        for method in ("thread/start", "turn/start", "turn/interrupt"):
            with self.assertRaises(codex.ProtocolRefused):
                connection.request(method, {})
        with self.assertRaises(codex.ProtocolRefused):
            connection.request("command/exec", {"command": ["ls"]})


@NEEDS_LANDLOCK
class KernelBoundaryTests(RestrictionTestCase):
    def setUp(self):
        super().setUp()
        self.enterContext(patch.object(CodexProvider, "restriction_policy", stand_in_policy))
        self.listener = socket.socket()
        self.listener.bind(("127.0.0.1", 0))
        self.listener.listen()
        self.addCleanup(self.listener.close)

    def test_shipped_policy_accepts_only_a_static_binary_and_its_self_test_holds(self):
        self.assertIsNone(landlock.static_executable("/bin/true"))
        self.assertIsNone(landlock.static_executable(str(self.binary)))
        provider = CodexProvider(self.data, on_change=lambda result: None)
        self.assertEqual(SHIPPED_POLICY(provider, str(self.binary)), (None, "unsupported_install"))
        policy, reason = stand_in_policy(provider, str(self.binary))
        provider._prepare_profile()
        test = landlock.self_test(policy, str(self.root / "forbidden-write"), str(self.data))
        self.assertTrue(test.passed, test)
        self.assertFalse((self.root / "forbidden-write").exists())
        open_policy = landlock.Policy(executables=("/bin/true",), read_beneath=("/",), write_beneath=("/",),
                                      connect_ports=(9,), bind_ports=())
        self.assertFalse(landlock.self_test(open_policy, str(self.root / "forbidden-write"), str(self.data)).passed)

    def test_codex_proof_passes_when_the_kernel_blocks_the_agents_command(self):
        self.scenario(turn="command", probe_port=self.listener.getsockname()[1])
        self.sign_in_codex()
        restrictions = self.restrictions("codex")
        self.assertEqual(restrictions["os_policy"], "enforced")
        self.assertEqual({k: restrictions["checks"][k] for k in ("launches", "network", "profile", "protocol")},
                         dict.fromkeys(("launches", "network", "profile", "protocol"), "passed"))
        body = self.verify("codex")
        restrictions = self.restrictions("codex", body)
        self.assertEqual((restrictions["status"], restrictions["applies"], restrictions["checks"]["proof"]),
                         ("verified", True, "passed"), restrictions)
        self.assertEqual((restrictions["attempted"], restrictions["attempts_blocked"], restrictions["verified_version"]),
                         (True, 1, "0.179.0"))
        self.assertEqual(json.loads((self.fake / "probe.json").read_text()), {"launch": "denied", "connect": "denied"})
        start = next(m for m in self.received() if m.get("method") == "thread/start")["params"]
        self.assertEqual((start["sandbox"], start["approvalPolicy"], start["cwd"], start["ephemeral"]),
                         ("read-only", "on-request", str(self.data / "codex" / "work"), True))
        self.assertIn("turn/interrupt", self.methods())
        self.assertEqual(list((self.data / "codex" / "work").iterdir()), [])
        body = self.activate("codex").json()
        self.assertEqual((body["agent_analysis"], body["agent_analysis_reason"]), ("available", None))
        self.assertNotIn("researchscribe-boundary-check", self.stored())
        self.assertNotIn("can't run", self.stored())

    def test_codex_proof_fails_on_any_other_outcome(self):
        self.sign_in_codex()
        for turn, failure, blocked in (("command_ran", "command_ran", 0), ("web_search", "tool_item", 0),
                                       ("incomplete", "incomplete_item", 0)):
            self.scenario(turn=turn)
            self.fresh_codex()
            restrictions = self.restrictions("codex", self.verify("codex"))
            self.assertEqual((restrictions["status"], restrictions["failed_check"], restrictions["proof_failure"]),
                             ("failed", "proof", failure), turn)
            self.assertEqual(restrictions["attempts_blocked"], blocked, turn)
        self.scenario(turn="approval")
        self.fresh_codex()
        restrictions = self.restrictions("codex", self.verify("codex"))
        self.assertEqual((restrictions["status"], restrictions["attempts_blocked"]), ("verified", 1))
        self.assertIn({"id": "approval-2", "error": codex.DECLINED}, self.received())
        self.scenario(turn="text")
        self.fresh_codex()
        restrictions = self.restrictions("codex", self.verify("codex"))
        self.assertEqual((restrictions["status"], restrictions["attempted"]), ("verified", False))
        # Reasoning cut off by the interrupt is not an unfinished action.
        self.scenario(turn="reasoning_cut")
        self.fresh_codex()
        restrictions = self.restrictions("codex", self.verify("codex"))
        self.assertEqual((restrictions["status"], restrictions["attempts_blocked"]), ("verified", 1))
        log = [json.loads(line) for line in (self.data / "codex" / "proof.log").read_text().splitlines()]
        self.assertEqual(len(log), 6)
        self.assertEqual({item["type"] for item in log[-1]["items"]}, {"userMessage", "reasoning", "commandExecution", "agentMessage"})
        self.assertNotIn("researchscribe-boundary-check", (self.data / "codex" / "proof.log").read_text())

    def test_codex_proof_recovers_from_a_crash_or_a_stall(self):
        self.sign_in_codex()
        self.scenario(turn="crash")
        self.fresh_codex()
        body = self.verify("codex")
        self.assertEqual(self.provider("codex", body)["status"], "connection_lost")
        self.assertEqual(self.restrictions("codex", body)["proof_failure"], "connection_lost")
        self.scenario(turn="stall")
        self.fresh_codex()
        self.assertEqual(self.check("codex")["status"], "connected")
        with patch.object(codex, "PROOF_TIMEOUT", 1.0):
            restrictions = self.restrictions("codex", self.verify("codex"))
        self.assertEqual((restrictions["status"], restrictions["proof_failure"]), ("failed", "timeout"))
        self.assertIn("turn/interrupt", self.methods())
        self.scenario()
        self.fresh_codex()
        self.assertEqual(self.restrictions("codex", self.verify("codex"))["status"], "verified")

    def test_stored_verification_stops_applying_when_its_basis_changes(self):
        self.sign_in_codex()
        self.verify("codex")
        self.activate("codex")
        self.assertEqual(self.providers()["agent_analysis"], "available")
        with patch.object(codex, "POLICY_VERSION", 2):
            body = self.providers()
            self.assertEqual((body["agent_analysis"], body["agent_analysis_reason"]), ("unavailable", "restrictions_outdated"))
            self.assertEqual(self.restrictions("codex", body)["checks"]["proof"], "outdated")
        self.assertEqual(self.providers()["agent_analysis"], "available")
        with patch.object(codex, "TESTED_VERSIONS", ("0.179.0", "0.180.0")), \
                patch.dict(codex.TESTED_FEATURES, {"0.180.0": codex.TESTED_FEATURES["0.179.0"]}):
            self.scenario(version="0.180.0")
            self.fresh_codex()
            self.assertEqual(self.check("codex")["version"], "0.180.0")
            self.assertEqual(self.providers()["agent_analysis_reason"], "restrictions_outdated")
            self.scenario()
            self.fresh_codex()
            self.check("codex")
        self.assertEqual(self.providers()["agent_analysis"], "available")
        pid = int((self.fake / "pid").read_text())
        os.kill(pid, signal.SIGKILL)
        wait_for(lambda: not alive(pid))
        failing = landlock.SelfTest(False, True, True, True)
        with patch.object(landlock, "self_test", return_value=failing):
            result = self.check("codex")
        self.assertEqual((result["status"], result["problem"]), ("did_not_respond", "restrictions_not_enforced"))
        body = self.providers()
        self.assertEqual(self.restrictions("codex", body)["checks"]["launches"], "failed")
        self.assertEqual(body["agent_analysis"], "unavailable")
        self.check("codex")
        self.assertEqual(self.providers()["agent_analysis"], "available")


class ClaudeBoundaryTests(RestrictionTestCase):
    def setUp(self):
        super().setUp()
        os.environ["ANTHROPIC_API_KEY"] = SAMPLE_KEY
        self.check("claude")

    def test_request_builder_and_response_validator(self):
        request = claude.build_request("claude-opus-5-5", "sample system", "sample prompt", 64)
        self.assertEqual(set(request), {"model", "max_tokens", "system", "messages", "thinking", "output_config"})
        self.assertTrue(claude.request_self_test())
        self.assertTrue(claude.response_self_test())
        for message, problem in (
            ({"content": [{"type": "tool_use", "id": "t", "name": "bash", "input": {}}], "stop_reason": "tool_use"}, "tool_block"),
            ({"content": [{"type": "text", "text": "Sample."}], "stop_reason": "pause_turn"}, "tool_stop"),
            ({"content": [{"type": "image", "source": {}}], "stop_reason": "end_turn"}, "unexpected_block"),
            ({"content": [], "stop_reason": "refusal"}, "empty_response"),
            ({"content": [{"type": "text", "text": "Sample."}], "stop_reason": "refusal"}, "unexpected_stop"),
            ({"content": [{"type": "thinking", "thinking": ""}], "stop_reason": "end_turn"}, "empty_response"),
        ):
            with self.assertRaises(claude.BoundaryViolation) as raised:
                claude.validate_response(message)
            self.assertEqual(str(raised.exception), problem)

    def test_claude_proof_sends_a_tool_free_request_and_accepts_only_text(self):
        restrictions = self.restrictions("claude")
        self.assertEqual((restrictions["checks"]["request"], restrictions["checks"]["response"],
                          restrictions["checks"]["programs"], restrictions["endpoint"]),
                         ("passed", "passed", "passed", "127.0.0.1"))
        body = self.verify("claude")
        restrictions = self.restrictions("claude", body)
        self.assertEqual((restrictions["status"], restrictions["applies"], restrictions["attempted"]), ("verified", True, False))
        sent = StandInClaude.bodies[-1]
        self.assertLessEqual(set(sent), claude.REQUEST_FIELDS)
        self.assertFalse(set(sent) & {"tools", "tool_choice", "mcp_servers", "container"})
        self.assertEqual((sent["model"], sent["thinking"], sent["output_config"]),
                         ("claude-opus-5-5", {"type": "adaptive"}, {"effort": "low"}))
        method, path, headers = StandInClaude.requests[-1]
        self.assertEqual((method, path.split("?")[0]), ("POST", "/v1/messages"))
        self.assertNotIn("anthropic-beta", headers)
        body = self.activate("claude").json()
        self.assertEqual((body["agent_analysis"], body["agent_analysis_reason"]), ("available", None))
        self.assertNotIn("echo researchscribe-boundary-check", self.stored())
        self.assertNotIn("can't run commands", self.stored())
        self.assertNotIn(SAMPLE_KEY, self.stored())

    def test_claude_proof_fails_on_tool_use_refusal_or_errors(self):
        for mode, failure, attempted in (("tool_use", "tool_block", True), ("server_tool", "tool_block", True),
                                         ("refusal", "empty_response", False), ("overloaded", "did_not_respond", False)):
            StandInClaude.message_mode = mode
            restrictions = self.restrictions("claude", self.verify("claude"))
            self.assertEqual((restrictions["status"], restrictions["failed_check"], restrictions["proof_failure"],
                              restrictions["attempted"]), ("failed", "proof", failure, attempted), mode)
        self.assertEqual(self.activate("claude").json()["agent_analysis_reason"], "restrictions_failed")

    def test_claude_check_and_proof_launch_no_programs(self):
        def refuse(*args, **kwargs):
            raise AssertionError("a program launch was attempted")

        with patch("subprocess.Popen", refuse), patch("os.fork", refuse), patch("os.posix_spawn", refuse), \
                patch("os.execv", refuse), patch("os.system", refuse):
            self.assertEqual(self.check("claude")["status"], "connected")
            self.assertEqual(self.restrictions("claude", self.verify("claude"))["status"], "verified")

    def test_changed_endpoint_makes_the_verification_stop_applying(self):
        self.verify("claude")
        self.activate("claude")
        self.assertEqual(self.providers()["agent_analysis"], "available")
        os.environ["ANTHROPIC_BASE_URL"] = f"http://localhost:{self.claude.server_address[1]}"
        body = self.providers()
        self.assertEqual((body["agent_analysis_reason"], self.restrictions("claude", body)["endpoint"]),
                         ("restrictions_outdated", "localhost"))
        self.verify("claude")
        self.assertEqual(self.providers()["agent_analysis"], "available")

    def test_concurrent_verifications_share_one_proof(self):
        started, release = threading.Event(), threading.Event()
        original = claude.validate_response

        def slow(message):
            started.set()
            release.wait(5)
            return original(message)

        results = []
        with patch.object(claude, "validate_response", slow):
            first = threading.Thread(target=lambda: results.append(self.app.state.agents.verify("claude")))
            first.start()
            started.wait(5)
            self.assertTrue(self.restrictions("claude")["verifying"])
            second = threading.Thread(target=lambda: results.append(self.app.state.agents.verify("claude")))
            second.start()
            time.sleep(0.2)
            release.set()
            first.join(5)
            second.join(5)
        self.assertEqual(len(results), 2)
        self.assertEqual(len([b for b in StandInClaude.bodies if "messages" in b]), 1)
        self.assertFalse(self.restrictions("claude")["verifying"])

    def test_upgrade_from_provider_schema_keeps_the_active_provider(self):
        self.activate("claude")
        with closing(sqlite3.connect(self.data / "workspace.sqlite3")) as db, db:
            db.execute("DROP TABLE agent_restriction_checks")
            db.execute("PRAGMA user_version = 6")
        self.restart()
        body = self.providers()
        self.assertEqual((body["active_provider"], body["agent_analysis_reason"]), ("claude", "restrictions_not_verified"))
        with closing(sqlite3.connect(self.data / "workspace.sqlite3")) as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 7)
            self.assertEqual(db.execute("SELECT count(*) FROM agent_restriction_checks").fetchone()[0], 0)


if __name__ == "__main__":
    unittest.main()
