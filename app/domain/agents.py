"""Agent provider records and the active-provider choice.

Only finished check results are stored, without email, tokens, keys, user IDs
or protocol messages. Checking, a pending sign-in and a lost connection are
runtime states that each provider reports on top of its stored result.

Restriction verifications are stored per provider with a fingerprint of what
they depend on. Whether a stored verification still applies is decided when the
view is built, from local facts only, so agent analysis turns off as soon as
the provider version, the policy or the endpoint changes.
"""

from dataclasses import dataclass, field
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
import threading

from app.adapters.agents import CheckResult
from app.adapters.agents.claude import DEFAULT_MODEL, ClaudeProvider
from app.adapters.agents.codex import TESTED_VERSIONS, CodexProvider, LoginNotFound, ProviderUnavailable
from app.domain.storage import workspace_database


PROVIDERS = ("codex", "claude")
NAMES = {"codex": "Codex App Server", "claude": "Claude"}
CHECK_FIELDS = ("status", "problem", "version", "account_kind", "plan", "model_count", "default_model", "checked_at")
RESTRICTION_FIELDS = (
    "status", "failed_check", "proof_failure", "checks", "attempted", "attempts_blocked", "fingerprint", "verified_at",
)
STATIC_CHECKS = {"codex": ("launches", "network", "profile", "protocol"), "claude": ("request", "response", "programs")}

__all__ = ["AgentService", "AgentSettingsConflict", "LoginNotFound", "ProviderNotAvailable", "ProviderUnavailable"]


class AgentSettingsConflict(Exception):
    pass


class ProviderNotAvailable(Exception):
    pass


@dataclass(frozen=True)
class AgentSettings:
    active_provider: str | None
    revision: int

    @property
    def etag(self):
        return f'"agent-{self.revision}"'


def read_settings(db: sqlite3.Connection):
    row = db.execute("SELECT active_provider, revision FROM agent_settings WHERE id = 1").fetchone()
    if row is None:
        raise sqlite3.DatabaseError("Agent settings record missing")
    return AgentSettings(row["active_provider"], row["revision"])


def read_checks(db: sqlite3.Connection):
    rows = db.execute(f"SELECT provider, {', '.join(CHECK_FIELDS)} FROM agent_provider_checks").fetchall()
    return {row["provider"]: {field: row[field] for field in CHECK_FIELDS} for row in rows}


def record_check(directory: Path, provider: str, result: CheckResult):
    with workspace_database(directory, write=True) as db:
        db.execute(f"""
            INSERT INTO agent_provider_checks (provider, {', '.join(CHECK_FIELDS)}) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT (provider) DO UPDATE SET {', '.join(f'{field} = excluded.{field}' for field in CHECK_FIELDS)}
        """, (
            provider, result.status, result.problem, result.version, result.account_kind, result.plan,
            result.model_count, result.default_model, datetime.now(timezone.utc).isoformat(),
        ))


def read_restrictions(db: sqlite3.Connection):
    rows = db.execute(f"SELECT provider, {', '.join(RESTRICTION_FIELDS)} FROM agent_restriction_checks").fetchall()
    found = {}
    for row in rows:
        values = {name: row[name] for name in RESTRICTION_FIELDS}
        try:
            checks = json.loads(values["checks"])
        except ValueError:
            checks = {}
        values["checks"] = checks if isinstance(checks, dict) else {}
        values["attempted"] = bool(values["attempted"])
        found[row["provider"]] = values
    return found


def record_restrictions(directory: Path, provider: str, values: dict):
    with workspace_database(directory, write=True) as db:
        db.execute(f"""
            INSERT INTO agent_restriction_checks (provider, {', '.join(RESTRICTION_FIELDS)}) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT (provider) DO UPDATE SET {', '.join(f'{name} = excluded.{name}' for name in RESTRICTION_FIELDS)}
        """, (
            provider, values["status"], values["failed_check"], values["proof_failure"], json.dumps(values["checks"]),
            int(values["attempted"]), values["attempts_blocked"], values["fingerprint"],
            datetime.now(timezone.utc).isoformat(),
        ))


@dataclass
class Flight:
    done: threading.Event = field(default_factory=threading.Event)
    error: BaseException | None = None


def effective_status(stored: dict | None, runtime: dict):
    if runtime["lost"]:
        return "connection_lost"
    if runtime["login"] is not None:
        return "sign_in_pending"
    return stored["status"] if stored else "not_checked"


def analysis_state(active: dict | None):
    """Agent analysis is available only through a connected active provider whose verification applies."""
    if active is None:
        return "unavailable", "no_active_provider"
    if active["status"] != "connected":
        return "unavailable", "provider_not_connected"
    restrictions = active["restrictions"]
    if restrictions["status"] == "not_verified":
        return "unavailable", "restrictions_not_verified"
    if restrictions["status"] == "failed":
        return "unavailable", "restrictions_failed"
    if not restrictions["applies"]:
        return "unavailable", "restrictions_outdated"
    return "available", None


class AgentService:
    def __init__(self, directory: Path, providers: dict | None = None):
        self.directory = directory
        self.providers = providers or {
            "codex": CodexProvider(directory, on_change=lambda result: self._record_quietly("codex", result)),
            "claude": ClaudeProvider(),
        }
        self.flights: dict[str, Flight] = {}
        self.flight_lock = threading.Lock()

    def _record_quietly(self, key: str, result: CheckResult):
        try:
            record_check(self.directory, key, result)
        except (OSError, sqlite3.Error):
            pass

    def _restrictions(self, key: str, stored_check: dict | None, stored: dict | None):
        """Merge the live static checks with the stored verification and decide whether it applies."""
        provider = self.providers[key]
        live = provider.restriction_checks()
        recorded = stored["checks"] if stored else {}
        checks = {}
        for name in STATIC_CHECKS[key]:
            result = live["checks"].get(name, "not_checked")
            checks[name] = recorded.get(name, "not_checked") if result == "not_checked" else result
        current = provider.fingerprint(stored_check["version"] if stored_check else None)
        live_failed = any(result == "failed" for result in live["checks"].values())
        applies = bool(
            stored and stored["status"] == "verified" and stored["fingerprint"] is not None
            and stored["fingerprint"] == current and not live_failed
        )
        if stored is None:
            proof = "not_run"
        elif stored["status"] == "verified":
            proof = "passed" if applies else "outdated"
        else:
            proof = "failed" if stored["failed_check"] == "proof" else "not_run"
        checks["proof"] = proof
        with self.flight_lock:
            verifying = key in self.flights
        return {
            "status": "not_verified" if stored is None else stored["status"],
            "applies": applies,
            "verifying": verifying,
            "checks": checks,
            "failed_check": None if stored is None else stored["failed_check"],
            "proof_failure": None if stored is None else stored["proof_failure"],
            "attempted": None if stored is None else stored["attempted"],
            "attempts_blocked": None if stored is None else stored["attempts_blocked"],
            "verified_at": None if stored is None else stored["verified_at"],
            "verified_version": None if stored is None or stored["fingerprint"] is None else stored["fingerprint"].split("|")[1],
            **{name: value for name, value in live.items() if name != "checks"},
        }

    def _describe(self, key: str, stored: dict | None, restrictions: dict | None = None):
        runtime = self.providers[key].runtime()
        values = stored or dict.fromkeys(CHECK_FIELDS)
        provider = {
            "key": key,
            "name": NAMES[key],
            **{field: values[field] for field in CHECK_FIELDS},
            "status": effective_status(stored, runtime),
            "login": runtime["login"],
            "login_outcome": runtime["login_outcome"],
            "restrictions": self._restrictions(key, stored, restrictions),
        }
        if key == "codex":
            provider["version_tested"] = values["version"] in TESTED_VERSIONS if values["version"] else None
            provider["tested_versions"] = list(TESTED_VERSIONS)
            provider["credential_storage"] = runtime["credential_storage"]
        else:
            provider["preferred_model"] = DEFAULT_MODEL
        return provider

    def view(self):
        with workspace_database(self.directory) as db:
            settings, checks, restrictions = read_settings(db), read_checks(db), read_restrictions(db)
        providers = [self._describe(key, checks.get(key), restrictions.get(key)) for key in PROVIDERS]
        active = next((p for p in providers if p["key"] == settings.active_provider), None)
        analysis, reason = analysis_state(active)
        return {
            "active_provider": settings.active_provider,
            "active_available": None if active is None else active["status"] == "connected",
            "agent_analysis": analysis,
            "agent_analysis_reason": reason,
            "providers": providers,
        }, settings.etag

    def verify(self, key: str):
        """Run the static checks and the boundary proof once; concurrent callers share the result."""
        with self.flight_lock:
            flight = self.flights.get(key)
            owner = flight is None
            if owner:
                with workspace_database(self.directory) as db:
                    stored = read_checks(db).get(key)
                if effective_status(stored, self.providers[key].runtime()) != "connected":
                    raise ProviderNotAvailable
                flight = self.flights[key] = Flight()
        if not owner:
            flight.done.wait()
            if flight.error is not None:
                raise flight.error
            return self.view()
        try:
            self._verify(key)
        except BaseException as error:
            flight.error = error
            raise
        finally:
            with self.flight_lock:
                self.flights.pop(key, None)
            flight.done.set()
        return self.view()

    def _verify(self, key: str):
        provider = self.providers[key]
        result, proof = provider.verify()
        record_check(self.directory, key, result)
        live = provider.restriction_checks()["checks"]
        checks = {name: live.get(name, "not_checked") for name in STATIC_CHECKS[key]}
        static_failed = next((name for name in STATIC_CHECKS[key] if checks[name] != "passed"), None)
        checks["proof"] = "passed" if proof.passed else "failed"
        passed = proof.passed and static_failed is None
        record_restrictions(self.directory, key, {
            "status": "verified" if passed else "failed",
            "failed_check": None if passed else (static_failed or "proof"),
            "proof_failure": proof.failure,
            "checks": checks,
            "attempted": proof.attempted,
            "attempts_blocked": proof.attempts_blocked,
            "fingerprint": provider.fingerprint(result.version),
        })

    def check(self, key: str):
        record_check(self.directory, key, self.providers[key].check())
        return self.view()

    def set_active(self, key: str | None, expected_etag: str):
        with workspace_database(self.directory, write=True) as db:
            if read_settings(db).etag != expected_etag:
                raise AgentSettingsConflict
            if key is not None and effective_status(read_checks(db).get(key), self.providers[key].runtime()) != "connected":
                raise ProviderNotAvailable
            db.execute("UPDATE agent_settings SET active_provider = ?, revision = revision + 1 WHERE id = 1", (key,))
        return self.view()

    def start_login(self):
        try:
            self.providers["codex"].start_login()
        except ProviderUnavailable as unavailable:
            record_check(self.directory, "codex", unavailable.result)
            raise
        return self.view()

    def cancel_login(self, login_id: str):
        self.providers["codex"].cancel_login(login_id)
        return self.view()

    def logout(self):
        try:
            result = self.providers["codex"].logout()
        except ProviderUnavailable as unavailable:
            record_check(self.directory, "codex", unavailable.result)
            raise
        record_check(self.directory, "codex", result)
        return self.view()

    def close(self):
        for provider in self.providers.values():
            provider.close()
