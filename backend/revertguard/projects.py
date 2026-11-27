"""Owned connection contracts. Registration never grants AWS permissions."""

import hashlib
import json
import re
from typing import Annotated, Literal
from urllib.parse import urlsplit

from pydantic import Field, field_validator, model_validator

from .models import StrictModel

ProjectId = Annotated[str, Field(pattern=r"^[a-z][a-z0-9-]{2,47}$")]
AccountId = Annotated[str, Field(pattern=r"^\d{12}$")]
Region = Annotated[str, Field(pattern=r"^[a-z]{2}(?:-gov)?-[a-z]+-\d$")]


def safe_json(value):
    encoded = json.dumps(value, sort_keys=True, allow_nan=False)
    if len(encoded) > 8000:
        raise ValueError("Health-check data must be at most 8,000 characters")

    def inspect(item):
        if isinstance(item, dict):
            for key, child in item.items():
                if re.search(
                    r"password|secret|token|authorization|cookie|api.?key|access.?key", key, re.I
                ):
                    raise ValueError(
                        "Health checks cannot contain credentials or authentication data"
                    )
                inspect(child)
        elif isinstance(item, list):
            for child in item:
                inspect(child)

    inspect(value)
    return value


class HealthCheck(StrictModel):
    name: str = Field(pattern=r"^[a-z][a-z0-9_-]{1,39}$")
    transport: Literal["lambda", "https"] = "lambda"
    payload: dict = Field(default_factory=dict)
    expected: dict = Field(min_length=1)
    url: str | None = Field(default=None, max_length=2048)

    @field_validator("payload", "expected")
    @classmethod
    def check_data(cls, value):
        return safe_json(value)

    @model_validator(mode="after")
    def validate_transport(self):
        if self.transport == "https":
            parts = urlsplit(self.url or "")
            if (
                parts.scheme != "https"
                or not parts.hostname
                or parts.username
                or parts.password
                or parts.query
                or parts.fragment
                or parts.port not in (None, 443)
                or not re.fullmatch(r"[A-Za-z0-9.-]+", parts.hostname)
            ):
                raise ValueError(
                    "Use a public HTTPS health URL without credentials or query strings"
                )
        elif self.url is not None:
            raise ValueError("Lambda health checks use a payload, not a URL")
        if self.transport == "lambda":
            self.payload = self.payload or {"check": self.name}
            if (
                set(self.payload) != {"check"}
                or not isinstance(self.payload["check"], str)
                or self.payload["check"]
                not in {
                    "health",
                    "business",
                    "contract",
                    "checkout",
                    "pricing",
                }
            ):
                raise ValueError("Lambda probes use only the fixed read-only health-check protocol")
        elif self.payload:
            raise ValueError("HTTPS health checks are GET requests without a payload")
        return self


class LambdaConnection(StrictModel):
    kind: Literal["lambda"] = "lambda"
    function_name: str = Field(pattern=r"^[A-Za-z0-9_-]{1,64}$")
    alias: str = Field(pattern=r"^(?:dev|staging)(?:-[a-z0-9-]{1,30})?$")


class ECSConnection(StrictModel):
    kind: Literal["ecs"] = "ecs"
    cluster: str = Field(pattern=r"^[A-Za-z0-9_-]{1,100}$")
    service: str = Field(pattern=r"^[A-Za-z0-9_-]{1,100}$")
    deployment_mode: Literal["coordinated"] = "coordinated"


class CodeDeployConnection(StrictModel):
    kind: Literal["codedeploy"] = "codedeploy"
    application: str = Field(pattern=r"^[A-Za-z0-9_.-]{1,100}$")
    deployment_group: str = Field(pattern=r"^[A-Za-z0-9_.-]{1,100}$")
    deployment_mode: Literal["coordinated"] = "coordinated"


class StaticConnection(StrictModel):
    kind: Literal["cloudfront"] = "cloudfront"
    distribution_id: str = Field(pattern=r"^[A-Z0-9]{8,30}$")
    origin_id: str = Field(min_length=1, max_length=128)
    bucket: str = Field(pattern=r"^[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]$")
    release_prefix: str = Field(pattern=r"^releases/[A-Za-z0-9/_-]{0,100}$")

    @field_validator("release_prefix")
    @classmethod
    def normalize_prefix(cls, value):
        return value.rstrip("/") + "/"


Connection = Annotated[
    LambdaConnection | ECSConnection | CodeDeployConnection | StaticConnection,
    Field(discriminator="kind"),
]


class EventSource(StrictModel):
    kind: Literal["cloudwatch", "codepipeline"]
    name: str = Field(min_length=1, max_length=200, pattern=r"^[A-Za-z0-9_.:/#-]+$")


class ProjectCreate(StrictModel):
    id: ProjectId
    name: str = Field(min_length=3, max_length=100)
    account_id: AccountId
    region: Region = "us-east-1"
    environment: Literal["development", "staging"] = "development"
    connection: Connection
    log_group: str = Field(pattern=r"^[/A-Za-z0-9_.#-]{1,512}$")
    health_checks: list[HealthCheck] = Field(min_length=1, max_length=5)
    event_sources: list[EventSource] = Field(default_factory=list, max_length=5)

    @model_validator(mode="after")
    def validate_scope(self):
        if self.id == "checkout-dev":
            raise ValueError("checkout-dev is the built-in connection")
        if len({check.name for check in self.health_checks}) != len(self.health_checks):
            raise ValueError("Health-check names must be unique")
        transport = "lambda" if self.connection.kind == "lambda" else "https"
        if any(check.transport != transport for check in self.health_checks):
            raise ValueError(f"This connection requires {transport} health checks")
        if len({(source.kind, source.name) for source in self.event_sources}) != len(
            self.event_sources
        ):
            raise ValueError("Failure signal sources must be unique")
        return self


class Project(ProjectCreate):
    owner: str
    revision: int = Field(ge=1)
    created_at: str
    updated_at: str
    mode: Literal["local", "cloud"]
    status: Literal["simulation", "pending_review", "active", "paused"]
    healthy_release_id: str | None = None
    readiness: list[str] = Field(default_factory=list)

    @property
    def key(self):
        return hashlib.sha256(f"{self.owner}\0{self.id}".encode()).hexdigest()[:32]


class ReleaseCreate(StrictModel):
    label: str = Field(min_length=1, max_length=100)
    version: str = Field(min_length=1, max_length=512)
    artifact: dict = Field(default_factory=dict)

    @field_validator("artifact")
    @classmethod
    def validate_artifact(cls, value):
        return safe_json(value)


class Release(ReleaseCreate):
    id: str
    project_id: str
    project_key: str
    owner: str
    created_at: str
    verified_at: str | None = None
    verification: Literal["unverified", "healthy", "unhealthy", "simulation"] = "unverified"
    checks: list[dict] = Field(default_factory=list)


def connection_digest(project):
    data = project.model_dump(include=set(ProjectCreate.model_fields))
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


def resource_arn(project):
    prefix = f"arn:aws:{{service}}:{project.region}:{project.account_id}:"
    connection = project.connection
    match connection.kind:
        case "lambda":
            return prefix.format(service="lambda") + f"function:{connection.function_name}"
        case "ecs":
            return (
                prefix.format(service="ecs") + f"service/{connection.cluster}/{connection.service}"
            )
        case "codedeploy":
            return (
                prefix.format(service="codedeploy")
                + f"deploymentgroup:{connection.application}/{connection.deployment_group}"
            )
        case "cloudfront":
            return (
                f"arn:aws:cloudfront::{project.account_id}:"
                f"distribution/{connection.distribution_id}"
            )


def event_source_arn(project, source):
    service, kind = (
        ("cloudwatch", "alarm:") if source.kind == "cloudwatch" else ("codepipeline", "")
    )
    return f"arn:aws:{service}:{project.region}:{project.account_id}:{kind}{source.name}"
