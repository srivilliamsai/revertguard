import os
import re
import time
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, Header, Request
from fastapi.responses import JSONResponse
from pydantic import Field

from ..models import DecisionCreate, Deployment, DomainError, Incident, StrictModel


class CloudIncidentCreate(StrictModel):
    target_id: str = "checkout-dev"
    description: str = Field(min_length=5, max_length=2000)


class CloudHealth(StrictModel):
    status: Literal["ok"] = "ok"
    application: Literal["revertguard"] = "revertguard"
    mode: Literal["cloud"] = "cloud"
    agent: Literal["AgentCore managed harness"] = "AgentCore managed harness"
    release_revision: str = Field(pattern=r"^(unverified|[0-9a-f]{40})$")
    server_time: float


class RegistrationAvailability(StrictModel):
    status: Literal["closed", "open", "full"]


class CloudAccess(StrictModel):
    owner: str
    access: Literal["operator", "pending"]


def verified_identity(request, settings, now):
    # Mangum receives this event from the JWT-authorized API Gateway integration.
    # Browser headers, cookies and user-supplied owner fields are never identity sources.
    event = request.scope.get("aws.event", {})
    claims = event.get("requestContext", {}).get("authorizer", {}).get("jwt", {}).get("claims", {})
    groups = claims.get("cognito:groups", "")
    if isinstance(groups, str):
        groups = [group.strip("[]\"'") for group in re.split(r"[\s,]+", groups)]
    try:
        valid = (
            claims.get("iss") == settings.issuer
            and claims.get("client_id") == settings.client_id
            and claims.get("token_use") == "access"
            and float(claims["exp"]) > now
            and isinstance(claims.get("sub"), str)
            and 1 <= len(claims["sub"]) <= 128
        )
    except KeyError, TypeError, ValueError:
        valid = False
    if not valid:
        raise DomainError(401, "sign_in_required", "Sign in with an approved operator account.")
    return claims["sub"], isinstance(groups, list) and "operators" in groups


def verified_operator(request, settings, now):
    owner, approved = verified_identity(request, settings, now)
    if not approved:
        raise DomainError(401, "sign_in_required", "Sign in with an approved operator account.")
    return owner


def create_cloud_app(
    settings, *, service, projects=None, recovery_factory=None, registration_status=None
):
    app = FastAPI(
        title="RevertGuard AWS API",
        version="0.2.0",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    app.state.service = service

    @app.exception_handler(DomainError)
    async def domain_error(_request, error):
        return JSONResponse(
            {"code": error.code, "detail": error.detail},
            status_code=error.status,
            headers={"Retry-After": "30"} if error.status == 429 else None,
        )

    @app.middleware("http")
    async def response_headers(request, call_next):
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    def operator(request: Request):
        return verified_operator(request, settings, time.time())

    Owner = Annotated[str, Depends(operator)]

    @app.get("/api/health")
    def health() -> CloudHealth:
        revision = os.environ.get("REVERTGUARD_RELEASE_REVISION", "")
        return CloudHealth(
            release_revision=revision if re.fullmatch(r"[0-9a-f]{40}", revision) else "unverified",
            server_time=time.time(),
        )

    @app.get("/api/registration-status")
    def availability() -> RegistrationAvailability:
        return RegistrationAvailability(
            status=registration_status() if registration_status else "closed"
        )

    @app.get("/api/access-status")
    def access_status(request: Request) -> CloudAccess:
        owner, approved = verified_identity(request, settings, time.time())
        return CloudAccess(owner=owner, access="operator" if approved else "pending")

    @app.get("/api/session")
    def session(owner: Owner):
        return {"owner": owner, "display_name": "Operator", "mode": "cloud"}

    @app.get("/api/targets")
    def targets(owner: Owner) -> list[Deployment]:
        return [service.deployment()]

    @app.get("/api/stats")
    def stats(owner: Owner):
        return service.stats(owner)

    @app.post("/api/incidents", status_code=202)
    def create(
        body: CloudIncidentCreate,
        owner: Owner,
        idempotency_key: Annotated[str | None, Header()] = None,
    ) -> Incident:
        return service.create_incident(body, owner, idempotency_key=idempotency_key)

    @app.get("/api/incidents")
    def incidents(owner: Owner) -> list[Incident]:
        return service.list_incidents(owner)

    @app.get("/api/incidents/{incident_id}")
    def incident(incident_id: str, owner: Owner) -> Incident:
        return service.get_incident(incident_id, owner)

    @app.get("/api/incidents/{incident_id}/events")
    def events(incident_id: str, owner: Owner, after: int = 0):
        return [e for e in service.get_incident(incident_id, owner).events if e.id > after]

    @app.post("/api/incidents/{incident_id}/decision")
    def decide(
        incident_id: str,
        body: DecisionCreate,
        owner: Owner,
        idempotency_key: Annotated[str, Header()],
    ) -> Incident:
        return service.decide(incident_id, owner, body, idempotency_key)

    if projects is not None:
        from ..project_api import add_project_routes

        add_project_routes(app, operator, projects, recovery_factory)
    from ..dashboard import DashboardService
    from ..dashboard_api import add_dashboard_routes
    from .dashboard import CloudDashboardSource

    add_dashboard_routes(
        app,
        operator,
        DashboardService(
            CloudDashboardSource(service.store, settings.run_limit),
            service,
            mode="cloud",
            projects=projects,
            recovery_factory=recovery_factory,
            clock=service.clock,
        ),
    )
    return app
