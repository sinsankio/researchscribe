"""Codex App Server provider.

ResearchScribe starts `codex app-server` over stdio only when the researcher
asks for a check, sign-in or sign-out. The process runs with a dedicated
CODEX_HOME under the data directory, never the researcher's ~/.codex, and the
client may send only the methods listed in CLIENT_REQUESTS. Every request the
server sends to ResearchScribe, such as an approval prompt, is declined.
"""

from dataclasses import dataclass
import json
import os
from pathlib import Path
from queue import Empty, Queue
import re
import shutil
import subprocess
import threading

from app.adapters.agents import CheckResult


TESTED_VERSIONS = ("0.179.0",)
CLIENT_REQUESTS = frozenset({
    "initialize", "account/read", "account/login/start", "account/login/cancel", "account/logout", "model/list",
})
CLIENT_NOTIFICATIONS = frozenset({"initialized"})
REQUEST_TIMEOUT = 10.0
MODEL_PAGES = 10
DECLINED = {"code": -32601, "message": "ResearchScribe does not accept requests from the agent provider."}
# Credentials stay in a file inside the owner-only dedicated profile. Codex 0.179.0 also
# offers the OS keyring, but its keyring entries could not be confirmed to be separate
# per CODEX_HOME, so the keyring could reach the researcher's personal Codex sign-in.
CREDENTIAL_STORAGE = "file"
PROFILE_CONFIG = f"""# Written by ResearchScribe. This profile is separate from your personal Codex settings.
cli_auth_credentials_store = "{CREDENTIAL_STORAGE}"
check_for_update_on_startup = false

[analytics]
enabled = false
"""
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


class Connection:
    """One App Server child process and its newline-delimited JSON-RPC stream."""

    def __init__(self, binary: str, env: dict, work: Path, log: Path, on_notification, on_exit):
        self.log = open(log, "wb")
        try:
            self.process = subprocess.Popen(
                [binary, "app-server", "--listen", "stdio://"],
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

    def request(self, method: str, params: dict):
        if method not in CLIENT_REQUESTS:
            raise ProtocolRefused(method)
        with self.write_lock:
            request_id = self.next_id
            self.next_id += 1
            answer: Queue = Queue(1)
            self.pending[request_id] = answer
        self._write({"id": request_id, "method": method, "params": params})
        try:
            message = answer.get(timeout=REQUEST_TIMEOUT)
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
        self.root = directory / "codex"
        self.home = self.root / "home"
        self.work = self.root / "work"
        self.on_change = on_change
        self.lock = threading.RLock()
        self.state = threading.Lock()
        self.connection: Connection | None = None
        self.login: Login | None = None
        self.login_outcome: str | None = None
        self.lost = False
        self.version: str | None = None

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
        }

    def _prepare_profile(self):
        for folder in (self.root, self.home, self.work):
            folder.mkdir(mode=0o700, parents=True, exist_ok=True)
            folder.chmod(0o700)
        config = self.home / "config.toml"
        if not config.is_file() or config.read_text() != PROFILE_CONFIG:
            config.write_text(PROFILE_CONFIG)
        config.chmod(0o600)

    def _prepare(self) -> CheckResult | None:
        """Start a tested App Server if needed. Returns a failed check when it cannot."""
        binary = self._binary()
        if binary is None:
            return CheckResult("not_installed", "not_found")
        self._prepare_profile()
        try:
            output = subprocess.run(
                [binary, "--version"], capture_output=True, text=True, timeout=REQUEST_TIMEOUT,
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
            self._start(binary)
        return None

    def _start(self, binary: str):
        connection = Connection(
            binary, self._env(), self.work, self.root / "app-server.log", self._notification, self._exited,
        )
        with self.state:
            self.connection = connection
        connection.request("initialize", {"clientInfo": {"name": "researchscribe", "title": "ResearchScribe", "version": "0.1.0"}})
        connection.notify("initialized")

    def _disconnect(self):
        with self.state:
            connection, self.connection, self.login = self.connection, None, None
        if connection is not None:
            connection.close()

    def _exited(self, connection: Connection):
        with self.state:
            if self.connection is not connection:
                return
            self.connection, self.login, self.lost = None, None, True

    def _notification(self, connection: Connection, method: str, params: dict):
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
