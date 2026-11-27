"""Read models deliberately exclude approval secrets and raw application evidence."""

from typing import Literal

from pydantic import Field

from .models import StrictModel

DashboardRange = Literal["24h", "7d", "30d"]


class DashboardCoverage(StrictModel):
    limit: int = 500
    records: int
    truncated: bool
    from_at: str
    to_at: str


class DashboardScreening(StrictModel):
    checkpoint: str
    outcome: Literal["passed", "blocked", "unavailable", "simulation"]


class DashboardIncident(StrictModel):
    id: str
    project_id: str
    project_name: str
    description: str
    summary: str
    status: str
    recorded_status: str
    created_at: str
    updated_at: str
    origin: Literal["manual", "automatic", "simulated_event", "unknown"] = "unknown"
    href: str
    from_version: str | None = None
    to_version: str | None = None
    expires_at: float | None = None
    recovery_seconds: float | None = None
    approval_wait_seconds: float | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
    screening: list[DashboardScreening] = Field(default_factory=list)
    uncertain: bool = False


class DashboardProject(StrictModel):
    id: str
    name: str
    target_id: str
    kind: str
    status: str
    environment: str
    health: str = "unknown"
    health_checked_at: str | None = None
    current_version: str | None = None
    healthy_version: str | None = None
    automatic_detection: bool = False
    readiness: list[str] = Field(default_factory=list)
    href: str
    workspace_href: str | None = None


class DashboardMetrics(StrictModel):
    investigations: int
    awaiting_approval: int
    verified: int
    blocked: int
    needs_review: int
    failed: int
    outcomes: dict[str, int]
    recovery_seconds: float | None
    approval_wait_seconds: float | None
    input_tokens: int | None
    output_tokens: int | None
    usage_records: int


class DashboardBudget(StrictModel):
    used: int | None
    limit: int | None
    remaining: int | None
    scope: str


class DashboardDay(StrictModel):
    date: str
    investigations: int = 0
    verified: int = 0
    blocked: int = 0


class DashboardSnapshot(StrictModel):
    mode: Literal["local", "cloud"]
    range: DashboardRange
    as_of: str
    coverage: DashboardCoverage
    metrics: DashboardMetrics
    budget: DashboardBudget
    projects: list[DashboardProject]
    incidents: list[DashboardIncident]
    actions: list[DashboardIncident]
    trend: list[DashboardDay]


class DashboardIncidentPage(StrictModel):
    items: list[DashboardIncident]
    next_cursor: str | None = None
    coverage: DashboardCoverage


class DashboardHealthRefresh(StrictModel):
    project_id: str = Field(default="sandbox:checkout-dev", max_length=64)
