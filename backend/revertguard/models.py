from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Scenario(StrEnum):
    REGRESSION = "regression"
    INJECTION = "injection"
    HEALTHY = "healthy"
    DEPENDENCY = "dependency"


class IncidentCreate(StrictModel):
    target_id: str = "checkout-dev"
    description: str = Field(min_length=5, max_length=2000)
    scenario: Scenario = Scenario.REGRESSION


class DecisionCreate(StrictModel):
    decision: Literal["approve", "reject"]
    action_hash: str = Field(pattern=r"^[a-f0-9]{64}$")


class Evidence(StrictModel):
    id: str
    title: str
    source: str
    content: str
    quarantined: bool = False


class Proposal(StrictModel):
    id: str
    target_id: str
    function_name: str
    alias: str
    region: str
    expected_version: str
    target_version: str
    expected_revision: str
    owner: str
    runbook_version: str
    evidence_ids: list[str]
    expires_at: float
    action_hash: str


class Deployment(StrictModel):
    target_id: str = "checkout-dev"
    name: str = "Checkout API"
    function_name: str = "revertguard-checkout"
    alias: str = "dev"
    region: str = "us-east-1"
    environment: str = "development"
    current_version: str = "13"
    healthy_version: str = "12"
    revision: str
    health: Literal["healthy", "failing", "dependency_failure", "unknown"] = "failing"
    scenario: Scenario = Scenario.REGRESSION


class AuditEvent(StrictModel):
    id: int
    at: str
    stage: str
    title: str
    detail: str


class ExecutionResult(StrictModel):
    verified: bool
    from_version: str
    to_version: str
    checks_passed: int
    health_checks: list[dict]
    message: str


class Incident(StrictModel):
    id: str
    owner: str
    description: str
    scenario: Scenario
    status: Literal[
        "queued",
        "investigating",
        "awaiting_approval",
        "executing",
        "verified",
        "no_action",
        "needs_review",
        "rejected",
        "expired",
        "blocked",
        "failed",
    ]
    created_at: str
    updated_at: str
    summary: str = "Your investigation is queued."
    evidence: list[Evidence] = Field(default_factory=list)
    proposal: Proposal | None = None
    execution: ExecutionResult | None = None
    block_reason: str | None = None
    approval_gate: Literal["paused", "provider_unavailable"] | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    events: list[AuditEvent] = Field(default_factory=list)


class Recommendation(StrictModel):
    action: Literal["rollback", "no_action", "manual_review"]
    target_version: str | None = None
    summary: str = Field(max_length=1500)
    evidence_ids: list[str]


class DomainError(Exception):
    def __init__(self, status: int, code: str, detail: str):
        self.status = status
        self.code = code
        self.detail = detail
        super().__init__(detail)
