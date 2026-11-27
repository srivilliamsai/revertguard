import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated

from fastapi import BackgroundTasks, Depends, FastAPI, Header, Request, Response
from fastapi.responses import JSONResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .models import DecisionCreate, Deployment, DomainError, Incident, IncidentCreate
from .service import RecoveryService
from .store import Store

COOKIE = "revertguard_local_session"
ROOT = Path(__file__).resolve().parents[2]


def create_app(db_path: str | None = None, *, step_delay: float = 0.15) -> FastAPI:
    if os.environ.get("REVERTGUARD_MODE", "local") != "local":
        raise RuntimeError(
            "This build only supports local simulation. Cloud adapters are not deployed."
        )
    service = RecoveryService(
        Store(db_path or os.environ.get("REVERTGUARD_DB", str(ROOT / ".data/revertguard.sqlite3"))),
        step_delay=step_delay,
    )

    @asynccontextmanager
    async def lifespan(_app):
        service.recover_interrupted()
        local_recovery.recover_interrupted()
        yield

    app = FastAPI(title="RevertGuard local API", version="0.1.0", lifespan=lifespan)
    app.state.service = service
    app.add_middleware(
        TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"]
    )

    @app.middleware("http")
    async def protect_local_origin(request: Request, call_next):
        origin = request.headers.get("origin")
        allowed = {
            "http://127.0.0.1:4173",
            "http://localhost:4173",
            "http://127.0.0.1:5187",
            "http://localhost:5187",
            "http://127.0.0.1:8187",
            "http://localhost:8187",
        }
        if request.method not in {"GET", "HEAD", "OPTIONS"} and origin and origin not in allowed:
            return JSONResponse(
                {"code": "origin_denied", "detail": "Untrusted local origin."}, status_code=403
            )
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.exception_handler(DomainError)
    async def domain_error(_request: Request, error: DomainError):
        return JSONResponse(
            {"code": error.code, "detail": error.detail},
            status_code=error.status,
            headers={"Retry-After": "30"} if error.status == 429 else None,
        )

    def operator(request: Request) -> str:
        return service.authenticate(request.cookies.get(COOKIE))

    Owner = Annotated[str, Depends(operator)]

    @app.get("/api/health")
    def health():
        return {
            "status": "ok",
            "application": "revertguard",
            "mode": "local",
            "aws_connected": False,
            "agent": "deterministic simulation",
            "server_time": service.clock(),
        }

    @app.post("/api/local/session")
    def start_session(response: Response):
        token = service.create_session()
        response.set_cookie(
            COOKIE, token, httponly=True, samesite="strict", max_age=14400, path="/api"
        )
        return {"owner": "local-operator", "mode": "local", "display_name": "Local operator"}

    @app.get("/api/session")
    def session(owner: Owner):
        return {"owner": owner, "mode": "local", "display_name": "Local operator"}

    @app.delete("/api/session")
    def end_session(request: Request, response: Response):
        service.end_session(request.cookies.get(COOKIE))
        response.delete_cookie(COOKIE, path="/api")
        return {"signed_out": True}

    @app.get("/api/targets")
    def targets(owner: Owner) -> list[Deployment]:
        return [service.deployment()]

    @app.get("/api/stats")
    def stats(owner: Owner):
        return service.stats(owner)

    @app.post("/api/incidents", status_code=202)
    def create_incident(body: IncidentCreate, tasks: BackgroundTasks, owner: Owner) -> Incident:
        incident = service.create_incident(body, owner)
        tasks.add_task(service.investigate, incident.id)
        return incident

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
        tasks: BackgroundTasks,
        owner: Owner,
        idempotency_key: Annotated[str, Header()],
    ) -> Incident:
        incident = service.decide(incident_id, owner, body, idempotency_key)
        if incident.status == "executing":
            tasks.add_task(service.execute, incident.id)
        return incident

    @app.post("/api/local/deployment/advance")
    def advance(owner: Owner) -> Deployment:
        return service.advance_deployment()

    @app.post("/api/local/incidents/{incident_id}/expire")
    def expire(incident_id: str, owner: Owner) -> Incident:
        return service.expire_proposal(incident_id, owner)

    @app.get("/api/proof")
    def proof():
        path = ROOT / "artifacts/local-evaluation.json"
        if not path.exists():
            raise DomainError(
                503, "not_evaluated", "Run npm run evaluate to generate local test evidence."
            )
        return Response(path.read_text(), media_type="application/json")

    @app.get("/api/replay")
    def replay():
        path = ROOT / "artifacts/local-replay.json"
        if not path.exists():
            raise DomainError(
                503, "not_recorded", "Run npm run evaluate to capture a local recovery."
            )
        return Response(path.read_text(), media_type="application/json")

    from .project_api import add_project_routes
    from .project_local import LocalRecoveryFactory
    from .project_service import ProjectService
    from .project_store import LocalProjectStore

    projects = ProjectService(LocalProjectStore(service.store), mode="local")
    app.state.projects = projects
    local_recovery = LocalRecoveryFactory(service.store, projects)
    add_project_routes(app, operator, projects, local_recovery)
    from .dashboard import DashboardService
    from .dashboard_api import add_dashboard_routes
    from .dashboard_sources import LocalDashboardSource

    add_dashboard_routes(
        app,
        operator,
        DashboardService(
            LocalDashboardSource(service.store),
            service,
            mode="local",
            projects=projects,
            recovery_factory=local_recovery,
            clock=service.clock,
        ),
    )
    return app
