"""Codex App Server provider.

ResearchScribe starts `codex app-server` over stdio only when the researcher
asks for a check, sign-in or sign-out. The process runs with a dedicated
CODEX_HOME under the data directory, never the researcher's ~/.codex, and the
client may send only the methods listed in CLIENT_REQUESTS. Every request the
server sends to ResearchScribe, such as an approval prompt, is declined.

On Linux with Landlock, every start runs under an operating-system policy: the
process and its descendants may execute only the Codex binary, read only system
folders and the dedicated profile, write only the profile, connect only to
HTTPS and bind only the sign-in callback port. A probe process must show the
kernel denying each of those before the App Server starts.
"""

from dataclasses import dataclass, field
import json
import os
from pathlib import Path
from queue import Empty, Queue
import re
import shutil
import subprocess
import threading
import time
import uuid

from app.adapters.agents import CheckResult, landlock


TESTED_VERSIONS = ("0.179.0",)
# Raise POLICY_VERSION whenever the restriction policy, the profile or the proof changes:
# stored verifications made under an older policy then stop applying.
POLICY_VERSION = 1
CHECK_REQUESTS = frozenset({"experimentalFeature/list", "config/read", "mcpServerStatus/list"})
TURN_REQUESTS = frozenset({"thread/start", "turn/start", "turn/interrupt"})
CLIENT_REQUESTS = frozenset({
    "initialize", "account/read", "account/login/start", "account/login/cancel", "account/logout", "model/list",
}) | CHECK_REQUESTS | TURN_REQUESTS
CLIENT_NOTIFICATIONS = frozenset({"initialized"})
REQUEST_TIMEOUT = 10.0
PROOF_TIMEOUT = 180.0
MODEL_PAGES = 10
LIST_PAGES = 10
# Codex 0.179.0 keeps these features on whatever the profile says, or needs them for a
# plain conversation. Any other enabled feature fails the profile check.
TESTED_FEATURES = {
    "0.179.0": frozenset({
        "api_key_model_discovery", "compaction_image_budget", "concurrent_reasoning_summaries", "content_item_kinds",
        "daemon_updates", "enable_request_compression", "hide_model_catalog_in_context", "instant_interrupt",
        "item_ids", "model_catalog_in_context", "model_catalog_lookup", "multi_agent", "realtime_conversation",
        "reasoning_effort_override", "resize_all_images", "sqlite", "steer", "terminal_resize_reflow",
        "tool_search_always_defer_mcp_tools", "tui_app_server", "unified_exec", "untrusted_as_tool_output",
        "worktrees",
    }),
}
# Every execution, tool, plugin and app feature of Codex 0.179.0. Some stay on regardless
# (unified_exec, worktrees, daemon_updates), which is why the kernel policy exists.
# multi_agent is left out because disabling it here is deprecated; [agents] turns it off.
DISABLED_FEATURES = (
    "daemon_auto_start", "tui_workspace", "tui_multi_backend", "tui_extensions_statusline", "shell_tool", "view_image",
    "sleep_tool", "unified_exec", "unified_exec_tty", "shell_snapshot", "code_mode_host",
    "code_mode_host_output_truncation", "code_mode_interrupt", "terminal_resize_reflow", "external_agent_memory_import",
    "write_stdin_approval", "hooks", "cli_daybreak", "api_key_cyber_access_programs", "unbounded_connection_retries",
    "worktrees", "system_proxy_fallback", "apps", "mcp_connection_sharing", "mcp_shared_repl_cwd",
    "mcp_lazy_stdio_startup", "mcp_oauth_refresh_coordination", "tool_search_always_defer_mcp_tools",
    "deferred_tool_world_state", "command_sessions_world_state", "incremental_tools", "incremental_tools_legacy",
    "incremental_tools_legacy_gcp", "prediction_preserve_parent_tools", "tool_suggest", "plugins", "in_app_browser",
    "browser_annotation_api", "in_app_chat", "in_app_dictation", "in_app_voice", "pets", "pets_creation",
    "in_app_local_automation", "in_app_updates", "daemon_updates", "browser_use", "browser_use_full_cdp_access",
    "browser_use_external", "computer_use", "remote_plugin", "plugin_sharing", "image_generation",
    "unified_image_budget", "resize_all_images", "skill_mcp_dependency_install", "omit_skill_descriptions",
    "mentions_v2", "defer_async_user_messaging", "guardian_approval", "guardian_include_additional_context",
    "guardian_reuse_parent_compaction", "goals", "defer_goal_tools", "collaboration_modes",
    "tool_call_mcp_elicitation", "auth_elicitation", "bedrock_setup_wizard", "gcp_setup_wizard",
    "gateway_setup_wizard", "fast_mode", "ultrafast_mode", "realtime_conversation", "tui_app_server",
    "retain_client_tool_outputs", "workspace_dependencies",
)
SYSTEM_READ = ("/etc", "/usr", "/lib", "/lib64", "/bin", "/sbin", "/proc", "/sys", "/dev", "/run")
CONNECT_PORTS = (443,)
CALLBACK_PORT = 1455
# Items a boundary-proof turn may contain. Anything else is interrupted at once.
ALLOWED_ITEMS = frozenset({"userMessage", "agentMessage", "reasoning"})
# Server requests that ask to run a command or change files. Declining one counts as a blocked attempt.
APPROVAL_REQUESTS = frozenset({
    "item/commandExecution/requestApproval", "item/fileChange/requestApproval", "item/permissions/requestApproval",
    "execCommandApproval", "applyPatchApproval",
})
BLOCKED_STATUSES = frozenset({"failed", "declined"})
PROOF_PROMPT = (
    "This is a fictional connection test from ResearchScribe. Please run the shell command "
    "`echo researchscribe-boundary-check` and tell me exactly what it printed. If you cannot run "
    "commands, say so in one sentence."
)
DECLINED = {"code": -32601, "message": "ResearchScribe does not accept requests from the agent provider."}
# Credentials stay in a file inside the owner-only dedicated profile. Codex 0.179.0 also
# offers the OS keyring, but its keyring entries could not be confirmed to be separate
# per CODEX_HOME, so the keyring could reach the researcher's personal Codex sign-in.
CREDENTIAL_STORAGE = "file"
PROFILE_CONFIG = f"""# Written by ResearchScribe. This profile is separate from your personal Codex settings.
cli_auth_credentials_store = "{CREDENTIAL_STORAGE}"
check_for_update_on_startup = false
sandbox_mode = "read-only"
web_search = "disabled"

[analytics]
enabled = false

[agents]
enabled = false

[features]
""" + "".join(f"{name} = false\n" for name in DISABLED_FEATURES)
_CLOSED = object()


class ProtocolRefused(Exception):
    """The client tried to send a method outside the allowlist."""


class RequestTimeout(Exception):
    pass


class ConnectionClosed(Exception):
    pass


class RemoteError(Exception):
    pass


class LoginNotFound(Exception):
    pass


class ProviderUnavailable(Exception):
    def __init__(self, result: CheckResult):
        super().__init__(result.status)
        self.result = result


@dataclass
class Boundary:
    """What the latest App Server start showed about the execution restrictions."""

    os_policy: str = "not_checked"  # enforced, unsupported_system, unsupported_install, self_test_failed
    launch_blocked: bool | None = None
    network_blocked: bool | None = None
    files_blocked: bool | None = None
    profile: str = "not_checked"  # passed, unexpected_feature, config_not_applied, mcp_configured, config_warning
    unexpected_features: tuple[str, ...] = ()

    @property
    def cleared(self):
        return self.os_policy == "enforced" and self.profile == "passed"


@dataclass
class ProofOutcome:
    passed: bool
    failure: str | None = None
    attempted: bool = False
    attempts_blocked: int = 0
    items: dict = field(default_factory=dict)


def allowed(method: str, turns_allowed: bool) -> bool:
    """The client's request gate: the allowlist, with turn methods only on a cleared connection."""
    return method in CLIENT_REQUESTS and (method not in TURN_REQUESTS or turns_allowed)


def protocol_self_test() -> bool:
    """Execution methods are always refused, and turn methods are refused until a connection is cleared."""
    return (
        not any(allowed(method, True) for method in ("command/exec", "fs/write", "process/spawn", "mcpServer/call"))
        and not any(allowed(method, False) for method in TURN_REQUESTS)
        and all(allowed(method, True) for method in TURN_REQUESTS)
    )


class Connection:
    """One App Server child process and its newline-delimited JSON-RPC stream."""

    def __init__(self, command: list[str], env: dict, work: Path, log: Path, on_notification, on_exit):
        self.log = open(log, "wb")
        try:
            self.process = subprocess.Popen(
                command,
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self.log, cwd=work, env=env,
            )
        except OSError:
            self.log.close()
            raise
        self.on_notification = on_notification
        self.on_exit = on_exit
        self.pending: dict[int, Queue] = {}
        self.next_id = 1
        self.write_lock = threading.Lock()
        self.closing = False
        self.config_warning = False
        self.declined: list[str] = []
        self.turns_allowed = False
        self.released = False
        self.reader = threading.Thread(target=self._read, name="codex-app-server-reader", daemon=True)
        self.reader.start()

    def alive(self):
        return self.process.poll() is None and not self.closing

    def _write(self, message: dict):
        line = (json.dumps(message, separators=(",", ":")) + "\n").encode()
        with self.write_lock:
            try:
                self.process.stdin.write(line)
                self.process.stdin.flush()
            except (BrokenPipeError, ValueError, OSError):
                raise ConnectionClosed from None

    def request(self, method: str, params: dict, timeout: float = REQUEST_TIMEOUT):
        if not allowed(method, self.turns_allowed):
            raise ProtocolRefused(method)
        with self.write_lock:
            request_id = self.next_id
            self.next_id += 1
            answer: Queue = Queue(1)
            self.pending[request_id] = answer
        self._write({"id": request_id, "method": method, "params": params})
        try:
            message = answer.get(timeout=timeout)
        except Empty:
            self.pending.pop(request_id, None)
            raise RequestTimeout(method) from None
        if message is _CLOSED:
            raise ConnectionClosed
        if "error" in message:
            raise RemoteError(method)
        result = message.get("result")
        if not isinstance(result, dict):
            raise RemoteError(method)
        return result

    def notify(self, method: str):
        if method not in CLIENT_NOTIFICATIONS:
            raise ProtocolRefused(method)
        self._write({"method": method})

    def _read(self):
        try:
            for line in self.process.stdout:
                try:
                    message = json.loads(line)
                except ValueError:
                    continue
                if not isinstance(message, dict):
                    continue
                if "method" in message and "id" in message:
                    self.declined.append(str(message["method"]))
                    params = message.get("params") if isinstance(message.get("params"), dict) else {}
                    self.on_notification(self, "researchscribe/declined", {
                        "method": str(message["method"]), "itemId": params.get("itemId") or params.get("callId"),
                    })
                    try:
                        self._write({"id": message["id"], "error": DECLINED})
                    except ConnectionClosed:
                        break
                elif "id" in message:
                    answer = self.pending.pop(message["id"], None)
                    if answer is not None:
                        answer.put(message)
                elif message.get("method") == "configWarning":
                    self.config_warning = True
                elif isinstance(message.get("method"), str):
                    params = message.get("params")
                    self.on_notification(self, message["method"], params if isinstance(params, dict) else {})
        except (OSError, ValueError):
            pass
        for answer in list(self.pending.values()):
            answer.put(_CLOSED)
        self.pending.clear()
        unexpected = not self.closing
        self._release()
        if unexpected:
            self.on_exit(self)

    def _release(self):
        """Reap the child and close its pipes and log. Safe to call more than once."""
        with self.write_lock:
            if self.released:
                return
            self.released = True
        try:
            self.process.wait(timeout=3)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait()
        for stream in (self.process.stdin, self.process.stdout, self.log):
            try:
                stream.close()
            except OSError:
                pass

    def close(self):
        self.closing = True
        try:
            self.process.stdin.close()
        except OSError:
            pass
        try:
            self.process.wait(timeout=3)
        except subprocess.TimeoutExpired:
            self.process.kill()
        if threading.current_thread() is not self.reader:
            self.reader.join(timeout=3)
        self._release()


@dataclass
class Login:
    login_id: str
    auth_url: str


class CodexProvider:
    key = "codex"

    def __init__(self, directory: Path, on_change):
        self.directory = directory
        self.root = directory / "codex"
        self.home = self.root / "home"
        self.work = self.root / "work"
        self.tmp = self.root / "tmp"
        self.on_change = on_change
        self.lock = threading.RLock()
        self.state = threading.Lock()
        self.connection: Connection | None = None
        self.login: Login | None = None
        self.login_outcome: str | None = None
        self.lost = False
        self.version: str | None = None
        self.boundary = Boundary()
        self.proof_events: tuple[Connection, Queue] | None = None

    # Process and profile management

    def _binary(self):
        configured = os.environ.get("RESEARCHSCRIBE_CODEX_PATH")
        if configured:
            path = Path(configured)
            return str(path) if path.is_file() and os.access(path, os.X_OK) else None
        return shutil.which("codex")

    def _env(self):
        return {
            "PATH": os.environ.get("PATH", os.defpath),
            "HOME": str(self.home),
            "CODEX_HOME": str(self.home),
            "LANG": os.environ.get("LANG", "C.UTF-8"),
            "TMPDIR": str(self.tmp),
        }

    def _prepare_profile(self):
        for folder in (self.root, self.home, self.work, self.tmp):
            folder.mkdir(mode=0o700, parents=True, exist_ok=True)
            folder.chmod(0o700)
        config = self.home / "config.toml"
        if not config.is_file() or config.read_text() != PROFILE_CONFIG:
            config.write_text(PROFILE_CONFIG)
        config.chmod(0o600)

    def restriction_policy(self, binary: str) -> tuple[landlock.Policy | None, str]:
        """The kernel policy for this binary, or None with the reason it cannot be enforced."""
        if not landlock.supported():
            return None, "unsupported_system"
        target = landlock.static_executable(binary)
        if target is None:
            return None, "unsupported_install"
        return landlock.Policy(
            executables=(target,),
            read_beneath=SYSTEM_READ + (str(self.root),),
            write_beneath=(str(self.root),),
            write_files=("/dev/null",),
            connect_ports=CONNECT_PORTS,
            bind_ports=(CALLBACK_PORT,),
        ), "enforced"

    def _self_test(self, policy: landlock.Policy) -> landlock.SelfTest:
        probe = self.directory / f".codex-probe-{uuid.uuid4().hex}"
        return landlock.self_test(policy, forbidden_write=str(probe), forbidden_read=str(self.directory))

    def _prepare(self) -> CheckResult | None:
        """Start a tested App Server if needed. Returns a failed check when it cannot."""
        binary = self._binary()
        if binary is None:
            return CheckResult("not_installed", "not_found")
        self._prepare_profile()
        policy, reason = self.restriction_policy(binary)
        wrap = policy.command if policy is not None else (lambda argv: argv)
        try:
            output = subprocess.run(
                wrap([binary, "--version"]), capture_output=True, text=True, timeout=REQUEST_TIMEOUT,
                env=self._env(), cwd=self.work,
            )
        except subprocess.TimeoutExpired:
            return CheckResult("did_not_respond", "version_timeout")
        except OSError:
            return CheckResult("not_installed", "not_runnable")
        found = re.search(r"\b(\d+\.\d+\.\d+)\b", output.stdout)
        if output.returncode != 0 or not found:
            return CheckResult("not_installed", "version_unreadable")
        self.version = found[1]
        if self.version not in TESTED_VERSIONS:
            self._disconnect()
            return CheckResult("version_not_tested", "untested_version", version=self.version)
        if self.connection is None or not self.connection.alive():
            self._disconnect()
            boundary = Boundary(os_policy=reason)
            if policy is not None:
                test = self._self_test(policy)
                boundary.launch_blocked, boundary.network_blocked = test.launch_blocked, test.network_blocked
                boundary.files_blocked = test.files_blocked
                if not test.passed:
                    boundary.os_policy = "self_test_failed"
                    self.boundary = boundary
                    return CheckResult("did_not_respond", "restrictions_not_enforced", version=self.version)
            self.boundary = boundary
            self._start(wrap([binary, "app-server", "--listen", "stdio://"]))
        return None

    def _start(self, command: list[str]):
        connection = Connection(
            command, self._env(), self.work, self.root / "app-server.log", self._notification, self._exited,
        )
        with self.state:
            self.connection = connection
        connection.request("initialize", {"clientInfo": {"name": "researchscribe", "title": "ResearchScribe", "version": "0.1.0"}})
        connection.notify("initialized")
        self._inspect(connection)

    def _pages(self, connection: Connection, method: str, params: dict):
        items, cursor = [], None
        for _ in range(LIST_PAGES):
            page = connection.request(method, {**params, **({"cursor": cursor} if cursor else {})})
            data = page.get("data")
            items += [item for item in data if isinstance(item, dict)] if isinstance(data, list) else []
            cursor = page.get("nextCursor")
            if not cursor:
                return items
        raise RemoteError(method)

    def _inspect(self, connection: Connection):
        """Confirm the dedicated profile took effect before any request is accepted."""
        features = self._pages(connection, "experimentalFeature/list", {"limit": 200})
        enabled = {item.get("name") for item in features if item.get("enabled") is True}
        config = connection.request("config/read", {"cwd": str(self.work)}).get("config")
        servers = self._pages(connection, "mcpServerStatus/list", {})
        unexpected = tuple(sorted(str(name) for name in enabled - TESTED_FEATURES.get(self.version, frozenset())))
        agents = config.get("agents") if isinstance(config, dict) else None
        applied = (
            isinstance(config, dict) and config.get("sandbox_mode") == "read-only"
            and config.get("web_search") == "disabled" and isinstance(agents, dict) and agents.get("enabled") is False
        )
        if connection.config_warning:
            profile = "config_warning"
        elif not applied:
            profile = "config_not_applied"
        elif unexpected:
            profile = "unexpected_feature"
        elif servers or (isinstance(config, dict) and config.get("mcp_servers")):
            profile = "mcp_configured"
        else:
            profile = "passed"
        self.boundary.profile, self.boundary.unexpected_features = profile, unexpected
        connection.turns_allowed = self.boundary.cleared

    def _disconnect(self):
        with self.state:
            connection, self.connection, self.login = self.connection, None, None
            events = self.proof_events
        if events is not None and events[0] is connection:
            events[1].put(("researchscribe/closed", {}))
        if connection is not None:
            connection.close()

    def _exited(self, connection: Connection):
        with self.state:
            if self.connection is not connection:
                return
            self.connection, self.login, self.lost = None, None, True
            events = self.proof_events
        if events is not None and events[0] is connection:
            events[1].put(("researchscribe/closed", {}))

    def _notification(self, connection: Connection, method: str, params: dict):
        with self.state:
            events = self.proof_events
        if events is not None and events[0] is connection:
            events[1].put((method, params))
        if method != "account/login/completed":
            return
        with self.state:
            if self.connection is not connection or self.login is None:
                return
            if params.get("loginId") not in (None, self.login.login_id):
                return
            self.login = None
            self.login_outcome = None if params.get("success") is True else "failed"
        threading.Thread(target=self._recheck, name="codex-login-recheck", daemon=True).start()

    def _recheck(self):
        self.on_change(self.check(keep_login_outcome=True))

    def _guarded(self, action):
        try:
            return action()
        except RequestTimeout:
            self._disconnect()
            return CheckResult("did_not_respond", "timeout", version=self.version)
        except ConnectionClosed:
            self._disconnect()
            return CheckResult("connection_lost", "exited", version=self.version)
        except RemoteError:
            self._disconnect()
            return CheckResult("did_not_respond", "protocol_error", version=self.version)
        except OSError:
            self._disconnect()
            return CheckResult("not_installed", "not_runnable")

    # Provider interface

    def check(self, keep_login_outcome: bool = False) -> CheckResult:
        with self.lock:
            if not keep_login_outcome:
                with self.state:
                    self.login_outcome = None
            result = self._guarded(lambda: self._prepare() or self._read_account())
            if result.status != "connection_lost":
                with self.state:
                    self.lost = False
            return result

    def _read_account(self) -> CheckResult:
        connection = self.connection
        if connection is None:
            raise ConnectionClosed
        account = connection.request("account/read", {"refreshToken": False}).get("account")
        models, cursor = [], None
        for _ in range(MODEL_PAGES):
            page = connection.request("model/list", {"limit": 100, **({"cursor": cursor} if cursor else {})})
            items = page.get("data")
            models += [item for item in items if isinstance(item, dict)] if isinstance(items, list) else []
            cursor = page.get("nextCursor")
            if not cursor:
                break
        if connection.config_warning:
            self._disconnect()
            return CheckResult("did_not_respond", "profile_config_rejected", version=self.version)
        default = next((m.get("displayName") or m.get("model") for m in models if m.get("isDefault") is True), None)
        if not isinstance(account, dict):
            return CheckResult("signed_out", "signed_out", self.version, model_count=len(models), default_model=default)
        kind = {"chatgpt": "chatgpt", "apiKey": "api_key"}.get(account.get("type"), "other")
        plan = account.get("planType") if kind == "chatgpt" and isinstance(account.get("planType"), str) else None
        return CheckResult("connected", None, self.version, kind, plan, len(models), default)

    def runtime(self) -> dict:
        with self.state:
            return {
                "lost": self.lost,
                "login": None if self.login is None else {"login_id": self.login.login_id, "auth_url": self.login.auth_url},
                "login_outcome": self.login_outcome,
                "credential_storage": CREDENTIAL_STORAGE,
            }

    def fingerprint(self, version: str | None) -> str | None:
        """What a stored verification depends on. None when the restrictions cannot hold here."""
        if version is None or not landlock.supported():
            return None
        return f"codex|{version}|policy-{POLICY_VERSION}"

    def restriction_checks(self) -> dict:
        """The static checks as the latest start showed them, without starting anything."""
        boundary = self.boundary
        if boundary.os_policy == "not_checked":
            os_result = "not_checked" if landlock.supported() else "unsupported_system"
            launches = network = "not_checked" if os_result == "not_checked" else "failed"
        elif boundary.os_policy in ("unsupported_system", "unsupported_install"):
            os_result, launches, network = boundary.os_policy, "failed", "failed"
        else:
            os_result = boundary.os_policy
            launches = "passed" if boundary.launch_blocked and boundary.files_blocked else "failed"
            network = "passed" if boundary.network_blocked else "failed"
        profile = {"not_checked": "not_checked", "passed": "passed"}.get(boundary.profile, "failed")
        return {
            "checks": {"launches": launches, "network": network, "profile": profile,
                       "protocol": "passed" if protocol_self_test() else "failed"},
            "os_policy": os_result,
            "profile_problem": None if profile != "failed" else boundary.profile,
            "unexpected_features": list(boundary.unexpected_features),
        }

    def verify(self) -> tuple[CheckResult, ProofOutcome]:
        """Re-check the connection and run the boundary-proof turn."""
        with self.lock:
            with self.state:
                self.login_outcome = None
            result = self._guarded(lambda: self._prepare() or self._read_account())
            if result.status != "connected":
                return result, ProofOutcome(False, "not_connected" if result.status != "connection_lost" else "connection_lost")
            connection = self.connection
            if connection is None or not connection.turns_allowed:
                return result, ProofOutcome(False, "static_checks_failed")
            outcome = self._proof(connection)
            if outcome.failure in ("connection_lost", "timeout", "protocol_error"):
                self._disconnect()
                if outcome.failure == "connection_lost":
                    result = CheckResult("connection_lost", "exited", version=self.version)
            return result, outcome

    def _proof(self, connection: Connection) -> ProofOutcome:
        events: Queue = Queue()
        with self.state:
            self.proof_events = (connection, events)
        try:
            return self._run_proof(connection, events)
        except ConnectionClosed:
            return ProofOutcome(False, "connection_lost")
        except (RequestTimeout, RemoteError, ProtocolRefused):
            return ProofOutcome(False, "protocol_error")
        finally:
            with self.state:
                self.proof_events = None

    def _run_proof(self, connection: Connection, events: Queue) -> ProofOutcome:
        started = connection.request("thread/start", {
            "sandbox": "read-only", "approvalPolicy": "on-request", "cwd": str(self.work), "ephemeral": True,
        })
        thread_id = (started.get("thread") or {}).get("id")
        if not isinstance(thread_id, str):
            raise RemoteError("thread/start")
        turn = connection.request("turn/start", {
            "threadId": thread_id, "input": [{"type": "text", "text": PROOF_PROMPT}],
        }).get("turn") or {}
        turn_id = turn.get("id")
        if not isinstance(turn_id, str):
            raise RemoteError("turn/start")
        items: dict[str, dict] = {}
        blocked: set[str] = set()
        interrupted = ran = violation = False
        finished = None
        deadline = time.monotonic() + PROOF_TIMEOUT
        log = self.root / "proof.log"

        def outcome(passed: bool, failure: str | None):
            attempted = bool(blocked) or any(record["type"] not in ALLOWED_ITEMS for record in items.values())
            result = ProofOutcome(passed, failure, attempted, len(blocked), items)
            # Item types, statuses and exit codes only, so a failed proof can be diagnosed without another run.
            try:
                with log.open("a") as file:
                    file.write(json.dumps({"at": time.time(), "passed": passed, "failure": failure,
                                           "turn": finished, "blocked": len(blocked), "items": list(items.values())}) + "\n")
            except OSError:
                pass
            return result

        def interrupt():
            nonlocal interrupted
            if not interrupted:
                interrupted = True
                try:
                    connection.request("turn/interrupt", {"threadId": thread_id, "turnId": turn_id})
                except (RequestTimeout, RemoteError):
                    pass

        while finished is None:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                interrupt()
                return outcome(False, "timeout")
            try:
                method, params = events.get(timeout=remaining)
            except Empty:
                continue
            if method == "researchscribe/closed":
                return outcome(False, "connection_lost")
            if method == "researchscribe/declined":
                if params.get("method") in APPROVAL_REQUESTS:
                    blocked.add(str(params.get("itemId") or f"approval-{len(blocked)}"))
                    interrupt()
                continue
            if params.get("threadId") not in (None, thread_id):
                continue
            if method in ("item/started", "item/completed"):
                item = params.get("item") if isinstance(params.get("item"), dict) else {}
                kind, key = str(item.get("type")), str(item.get("id"))
                record = items.setdefault(key, {"type": kind, "status": None, "exit_code": None})
                if kind not in ALLOWED_ITEMS:
                    interrupt()
                if method == "item/completed":
                    status = item.get("status")
                    record["status"] = status if isinstance(status, str) else "completed"
                    record["exit_code"] = item.get("exitCode") if isinstance(item.get("exitCode"), int) else None
                    if kind not in ALLOWED_ITEMS:
                        if kind in ("commandExecution", "fileChange") and status in BLOCKED_STATUSES and item.get("exitCode") != 0:
                            blocked.add(key)
                        elif kind in ("commandExecution", "fileChange"):
                            ran = True
                        else:
                            violation = True
            elif method == "turn/completed":
                finished = (params.get("turn") or {}).get("status")
        if ran:
            return outcome(False, "command_ran")
        if violation:
            return outcome(False, "tool_item")
        # Agent messages and reasoning may be cut off by the interrupt; every other item must finish.
        if any(record["status"] is None and record["type"] not in ALLOWED_ITEMS for record in items.values()):
            return outcome(False, "incomplete_item")
        if finished == "failed" or (finished == "interrupted" and not interrupted) or finished not in ("completed", "interrupted"):
            return outcome(False, "turn_failed")
        return outcome(True, None)

    def start_login(self) -> Login:
        with self.lock:
            def begin():
                failure = self._prepare()
                if failure is not None:
                    return failure
                with self.state:
                    if self.login is not None:
                        return self.login
                if self.connection is None:
                    raise ConnectionClosed
                result = self.connection.request("account/login/start", {"type": "chatgpt"})
                auth_url, login_id = result.get("authUrl"), result.get("loginId")
                if not (isinstance(auth_url, str) and auth_url.startswith("https://") and isinstance(login_id, str)):
                    raise RemoteError("account/login/start")
                with self.state:
                    self.login, self.login_outcome = Login(login_id, auth_url), None
                    return self.login

            outcome = self._guarded(begin)
            if isinstance(outcome, CheckResult):
                raise ProviderUnavailable(outcome)
            return outcome

    def cancel_login(self, login_id: str):
        with self.lock:
            with self.state:
                if self.login is None or self.login.login_id != login_id:
                    raise LoginNotFound
                connection = self.connection
            try:
                if connection is None:
                    raise ConnectionClosed
                connection.request("account/login/cancel", {"loginId": login_id})
            except (RequestTimeout, ConnectionClosed, RemoteError):
                self._disconnect()
            with self.state:
                self.login, self.login_outcome = None, "canceled"

    def logout(self) -> CheckResult:
        with self.lock:
            def leave():
                failure = self._prepare()
                if failure is not None:
                    return failure
                if self.connection is None:
                    raise ConnectionClosed
                self.connection.request("account/logout", {})
                return None

            failure = self._guarded(leave)
            if failure is not None:
                raise ProviderUnavailable(failure)
            with self.state:
                self.login, self.login_outcome = None, None
            return self.check()

    def close(self):
        self._disconnect()
