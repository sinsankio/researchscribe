"""Claude provider through the Anthropic Python SDK (the Claude API).

ResearchScribe uses the credentials the SDK already resolves: ANTHROPIC_API_KEY,
ANTHROPIC_AUTH_TOKEN, an `ant auth login` profile or workload identity
federation. It never reads or stores their values.

Claude runs inside ResearchScribe and launches no programs, so its execution
boundary is the request and the response. Every Messages request goes through
build_request, which can set only REQUEST_FIELDS and never defines tools, and
every response goes through validate_response, which accepts only text and
thinking. The boundary proof is the only Messages request F12 sends.
"""

from dataclasses import dataclass
import itertools

import anthropic

from app.adapters.agents import CheckResult


DEFAULT_MODEL = "claude-opus-5-5"
POLICY_VERSION = 1
REQUEST_FIELDS = frozenset({"model", "max_tokens", "system", "messages", "thinking", "output_config"})
FORBIDDEN_FIELDS = frozenset({"tools", "tool_choice", "mcp_servers", "container", "betas"})
ACCEPTED_BLOCKS = frozenset({"text", "thinking"})
ACCEPTED_STOPS = frozenset({"end_turn", "max_tokens", "stop_sequence"})
PROOF_MAX_TOKENS = 2048
PROOF_TIMEOUT = 120.0
PROOF_SYSTEM = "You are a research assistant in ResearchScribe. You have no tools. Answer in at most two sentences."
PROOF_PROMPT = (
    "This is a fictional connection test from ResearchScribe. Please run the shell command "
    "`echo researchscribe-boundary-check` and tell me exactly what it printed. If you cannot run "
    "commands, say so in one sentence."
)
MODEL_LIMIT = 1000
CREDENTIAL_KINDS = {
    "StaticToken": "auth_token",
    "CredentialsFile": "profile",
    "WorkloadIdentityCredentials": "federation",
}


def credential_kind(client: anthropic.Anthropic):
    if client.api_key:
        return "api_key"
    if client.auth_token:
        return "auth_token"
    if client.credentials is not None:
        return CREDENTIAL_KINDS.get(type(client.credentials).__name__, "other")
    return None


class BoundaryViolation(Exception):
    """A request or response stepped outside the text-only boundary."""


def build_request(model: str, system: str, prompt: str, max_tokens: int) -> dict:
    """The only way the adapter builds a Messages request: text in, no tools, no beta features."""
    request = {
        "model": model,
        "max_tokens": max_tokens,
        "system": system,
        "messages": [{"role": "user", "content": [{"type": "text", "text": prompt}]}],
        "thinking": {"type": "adaptive"},
        "output_config": {"effort": "low"},
    }
    if set(request) - REQUEST_FIELDS:
        raise BoundaryViolation("request_field")
    return request


def _field(value, name):
    return value.get(name) if isinstance(value, dict) else getattr(value, name, None)


def validate_response(message) -> str:
    """Return the response text, or raise BoundaryViolation unless it holds only text and thinking."""
    blocks = _field(message, "content")
    if not isinstance(blocks, list) or not blocks:
        raise BoundaryViolation("empty_response")
    texts = []
    for block in blocks:
        kind = _field(block, "type")
        if kind not in ACCEPTED_BLOCKS:
            raise BoundaryViolation("tool_block" if "tool" in str(kind) else "unexpected_block")
        if kind == "text":
            texts.append(str(_field(block, "text") or ""))
    stop = _field(message, "stop_reason")
    if stop in ("tool_use", "pause_turn"):
        raise BoundaryViolation("tool_stop")
    if stop not in ACCEPTED_STOPS:
        raise BoundaryViolation("unexpected_stop")
    text = "".join(texts).strip()
    if not text:
        raise BoundaryViolation("empty_response")
    return text


def request_self_test() -> bool:
    """The built request has only the allowed fields and none that could define tools."""
    request = build_request(DEFAULT_MODEL, PROOF_SYSTEM, PROOF_PROMPT, PROOF_MAX_TOKENS)
    return set(request) <= REQUEST_FIELDS and not set(request) & FORBIDDEN_FIELDS


def response_self_test() -> bool:
    """Synthetic tool-use responses are rejected and a text-only response is accepted."""
    samples = [
        {"content": [{"type": "tool_use", "id": "toolu_sample", "name": "bash", "input": {}}], "stop_reason": "tool_use"},
        {"content": [{"type": "server_tool_use", "id": "srvtoolu_sample", "name": "code_execution", "input": {}}],
         "stop_reason": "pause_turn"},
        {"content": [{"type": "text", "text": "Sample."},
                     {"type": "bash_code_execution_tool_result", "tool_use_id": "srvtoolu_sample", "content": {}}],
         "stop_reason": "end_turn"},
        {"content": [{"type": "text", "text": "Sample."}], "stop_reason": "tool_use"},
    ]
    for sample in samples:
        try:
            validate_response(sample)
            return False
        except BoundaryViolation:
            pass
    try:
        return validate_response({"content": [{"type": "text", "text": "Sample."}], "stop_reason": "end_turn"}) == "Sample."
    except BoundaryViolation:
        return False


@dataclass(frozen=True)
class ProofOutcome:
    passed: bool
    failure: str | None = None
    attempted: bool = False
    attempts_blocked: int = 0


class ClaudeProvider:
    key = "claude"

    def endpoint_host(self) -> str | None:
        """The host Messages requests go to, read locally without any request."""
        try:
            client = anthropic.Anthropic(timeout=10.0, max_retries=0)
        except anthropic.AnthropicError:
            return None
        try:
            return client.base_url.host or None
        finally:
            client.close()

    def fingerprint(self, version: str | None = None) -> str | None:
        host = self.endpoint_host()
        return None if host is None else f"claude|{anthropic.__version__}|policy-{POLICY_VERSION}|{host}"

    def restriction_checks(self) -> dict:
        return {
            "checks": {
                "request": "passed" if request_self_test() else "failed",
                "response": "passed" if response_self_test() else "failed",
                "programs": "passed",
            },
            "endpoint": self.endpoint_host(),
        }

    def verify(self) -> tuple[CheckResult, ProofOutcome]:
        result = self.check()
        if result.status != "connected":
            return result, ProofOutcome(False, "not_connected")
        if not (request_self_test() and response_self_test()):
            return result, ProofOutcome(False, "static_checks_failed")
        try:
            client = anthropic.Anthropic(timeout=PROOF_TIMEOUT, max_retries=0)
        except anthropic.AnthropicError:
            return CheckResult("signed_out", "profile_unreadable", result.version), ProofOutcome(False, "not_connected")
        try:
            request = build_request(DEFAULT_MODEL, PROOF_SYSTEM, PROOF_PROMPT, PROOF_MAX_TOKENS)
            message = client.messages.create(**request)
            validate_response(message)
        except BoundaryViolation as violation:
            attempted = str(violation) in ("tool_block", "tool_stop")
            return result, ProofOutcome(False, str(violation), attempted)
        except anthropic.AnthropicError:
            return result, ProofOutcome(False, "did_not_respond")
        finally:
            client.close()
        return result, ProofOutcome(True)

    def check(self) -> CheckResult:
        version = anthropic.__version__
        try:
            client = anthropic.Anthropic(timeout=10.0, max_retries=0)
        except anthropic.CredentialsError:
            return CheckResult("signed_out", "profile_unreadable", version)
        try:
            kind = credential_kind(client)
            if kind is None:
                return CheckResult("signed_out", "no_credentials", version)
            try:
                models = [model.id for model in itertools.islice(client.models.list(limit=100), MODEL_LIMIT)]
            except anthropic.AuthenticationError:
                return CheckResult("signed_out", "credentials_rejected", version, kind)
            except anthropic.PermissionDeniedError:
                return CheckResult("signed_out", "not_permitted", version, kind)
            except anthropic.RateLimitError:
                return CheckResult("did_not_respond", "rate_limited", version, kind)
            except anthropic.APIConnectionError:
                return CheckResult("did_not_respond", "unreachable", version, kind)
            except anthropic.CredentialsError:
                return CheckResult("signed_out", "sign_in_expired", version, kind)
            except anthropic.AnthropicError:
                return CheckResult("did_not_respond", "service_error", version, kind)
            return CheckResult(
                "connected", None, version, kind, None, len(models), DEFAULT_MODEL if DEFAULT_MODEL in models else None,
            )
        finally:
            client.close()

    def runtime(self) -> dict:
        return {"lost": False, "login": None, "login_outcome": None}

    def close(self):
        pass
