"""Claude provider through the Anthropic Python SDK (the Claude API).

ResearchScribe uses the credentials the SDK already resolves: ANTHROPIC_API_KEY,
ANTHROPIC_AUTH_TOKEN, an `ant auth login` profile or workload identity
federation. It never reads or stores their values. A check lists models only;
F11 sends no Messages request and defines no tools.
"""

import itertools

import anthropic

from app.adapters.agents import CheckResult


DEFAULT_MODEL = "claude-opus-5-5"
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


class ClaudeProvider:
    key = "claude"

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
