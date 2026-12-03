"""Authenticated project and release endpoints shared by local and AWS apps."""

from typing import Annotated

from fastapi import BackgroundTasks, Depends, Header
from pydantic import Field

from .models import DecisionCreate, Deployment, DomainError, Incident, IncidentCreate, StrictModel
from .projects import Project, ProjectCreate, Release, ReleaseCreate


class HealthyReleaseSelection(StrictModel):
    release_id: str = Field(pattern=r"^[a-f0-9]{32}$")
    expected_revision: int = Field(ge=1)


class ProjectRevision(StrictModel):
    expected_revision: int = Field(ge=1)


class ProjectIncidentCreate(StrictModel):
    target_id: str
    description: str = Field(min_length=5, max_length=2000)


class SimulatedFailure(StrictModel):
    event_id: str = Field(pattern=r"^[a-zA-Z0-9-]{8,100}$")


def add_project_routes(app, operator, projects, recovery_factory):
    Owner = Annotated[str, Depends(operator)]

    @app.get("/api/projects")
    def list_projects(owner: Owner) -> list[Project]:
        return projects.list(owner)

    @app.post("/api/projects", status_code=201)
    def register_project(body: ProjectCreate, owner: Owner) -> Project:
        return projects.register(body, owner)

    @app.get("/api/projects/{project_id}")
    def get_project(project_id: str, owner: Owner) -> Project:
        return projects.get(project_id, owner)

    @app.get("/api/projects/{project_id}/releases")
    def releases(project_id: str, owner: Owner) -> list[Release]:
        return projects.releases(project_id, owner)

    @app.post("/api/projects/{project_id}/releases", status_code=201)
    def create_release(project_id: str, body: ReleaseCreate, owner: Owner) -> Release:
        return projects.save_release(project_id, body, owner)

    @app.post("/api/projects/{project_id}/healthy-release")
    def select_healthy(project_id: str, body: HealthyReleaseSelection, owner: Owner) -> Project:
        return projects.select_healthy(project_id, body.release_id, owner, body.expected_revision)

    @app.post("/api/projects/{project_id}/pause")
    def pause(project_id: str, body: ProjectRevision, owner: Owner) -> Project:
        return projects.pause(project_id, owner, body.expected_revision)

    @app.get("/api/projects/{project_id}/connection-plan")
    def plan(project_id: str, owner: Owner):
        return projects.plan(project_id, owner)

    @app.post("/api/projects/{project_id}/resume")
    def resume(project_id: str, body: ProjectRevision, owner: Owner) -> Project:
        return projects.resume(project_id, owner, body.expected_revision)

    def recovery(project_id, owner):
        project = projects.get(project_id, owner)
        if project.status not in {"active", "simulation"} or not project.healthy_release_id:
            raise DomainError(
                409,
                "connection_inactive",
                "Select a verified healthy release and complete connection setup first.",
            )
        return recovery_factory(project)

    @app.get("/api/projects/{project_id}/recovery/targets")
    def targets(project_id: str, owner: Owner) -> list[Deployment]:
        return [recovery(project_id, owner).deployment()]

    @app.get("/api/projects/{project_id}/recovery/stats")
    def stats(project_id: str, owner: Owner):
        return recovery(project_id, owner).stats(owner)

    @app.get("/api/projects/{project_id}/recovery/incidents")
    def incidents(project_id: str, owner: Owner) -> list[Incident]:
        return recovery(project_id, owner).list_incidents(owner)

    @app.post("/api/projects/{project_id}/recovery/incidents", status_code=202)
    def investigate(
        project_id: str,
        body: ProjectIncidentCreate,
        tasks: BackgroundTasks,
        owner: Owner,
        idempotency_key: Annotated[str | None, Header()] = None,
    ) -> Incident:
        service = recovery(project_id, owner)
        if body.target_id != project_id:
            raise DomainError(403, "target_denied", "Choose the registered project target.")
        if projects.mode != "local":
            return service.create_incident(body, owner, idempotency_key=idempotency_key)
        result = service.create_incident(IncidentCreate(**body.model_dump()), owner)
        tasks.add_task(service.investigate, result.id)
        return result

    @app.get("/api/projects/{project_id}/recovery/incidents/{incident_id}")
    def incident(project_id: str, incident_id: str, owner: Owner) -> Incident:
        project = projects.get(project_id, owner)
        if project.status in {"active", "simulation"} and project.healthy_release_id:
            try:
                service = recovery_factory(project)
            except DomainError as error:
                if error.code not in {
                    "permissions_pending",
                    "release_pending",
                    "connection_inactive",
                }:
                    raise
                return projects.store.recorded_incident(project, incident_id).model_copy(
                    update={"approval_gate": "provider_unavailable"}
                )
            return service.get_incident(incident_id, owner)
        return projects.store.recorded_incident(project, incident_id)

    @app.get("/api/projects/{project_id}/recovery/incidents/{incident_id}/events")
    def events(project_id: str, incident_id: str, owner: Owner, after: int = 0):
        return [
            event for event in incident(project_id, incident_id, owner).events if event.id > after
        ]

    @app.post("/api/projects/{project_id}/recovery/incidents/{incident_id}/decision")
    def decide(
        project_id: str,
        incident_id: str,
        body: DecisionCreate,
        tasks: BackgroundTasks,
        owner: Owner,
        idempotency_key: Annotated[str, Header()],
    ) -> Incident:
        service = recovery(project_id, owner)
        result = service.decide(incident_id, owner, body, idempotency_key)
        if projects.mode == "local" and result.status == "executing":
            tasks.add_task(service.execute, result.id)
        return result

    if projects.mode == "local":

        @app.post("/api/projects/{project_id}/local/failure")
        def simulate_failure(
            project_id: str,
            tasks: BackgroundTasks,
            owner: Owner,
            body: SimulatedFailure | None = None,
        ):
            service = recovery(project_id, owner)
            import uuid
            from datetime import UTC, datetime

            from .failure_events import FailureBinding
            from .projects import event_source_arn

            project = projects.get(project_id, owner)
            source = next((row for row in project.event_sources if row.kind == "cloudwatch"), None)
            alarm_name = source.name if source else f"local-simulation-{project.id}"
            source_arn = (
                event_source_arn(project, source)
                if source
                else f"arn:aws:cloudwatch:{project.region}:{project.account_id}:alarm:{alarm_name}"
            )
            event_id = body.event_id if body else uuid.uuid4().hex
            timestamp = datetime.now(UTC).isoformat()
            event = {
                "id": event_id,
                "account": project.account_id,
                "region": project.region,
                "source": "aws.cloudwatch",
                "detail-type": "CloudWatch Alarm State Change",
                "time": timestamp,
                "resources": [source_arn],
                "detail": {
                    "alarmName": alarm_name,
                    "state": {"value": "ALARM", "timestamp": timestamp},
                    "previousState": {"value": "OK"},
                },
            }
            # Stable receipt for retries of this explicitly simulated signal.
            from .failure_events import validate_failure_event

            signal = validate_failure_event(
                event,
                FailureBinding(
                    project_id, owner, project.account_id, project.region, (source_arn,)
                ),
                service.clock(),
            )
            result = service.create_incident(
                IncidentCreate(
                    target_id=project_id, description="Local simulation. " + signal.description
                ),
                owner,
                receipt=("SIMULATED#" + event_id, {}),
            )
            tasks.add_task(service.investigate, result.id)
            return {"mode": "local", "simulation": True, "incident_id": result.id}
