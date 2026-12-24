"""Agent provider adapters.

Every provider implements the same small interface so later features can use
whichever provider the researcher made active. F11 needs only checks and
sign-in; no provider receives prompts or project material yet.
"""

from dataclasses import dataclass
from typing import Protocol


STATUSES = ("connected", "signed_out", "not_installed", "version_not_tested", "did_not_respond", "connection_lost")


@dataclass(frozen=True)
class CheckResult:
    status: str
    problem: str | None = None
    version: str | None = None
    account_kind: str | None = None
    plan: str | None = None
    model_count: int | None = None
    default_model: str | None = None

    def __post_init__(self):
        if self.status not in STATUSES:
            raise ValueError(f"Unknown provider status {self.status}")


class AgentProvider(Protocol):
    key: str

    def check(self) -> CheckResult: ...

    def runtime(self) -> dict: ...

    def close(self) -> None: ...
