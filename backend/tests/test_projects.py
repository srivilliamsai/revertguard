"""Registration is owned, versioned, inert in cloud and isolated in simulation."""

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from revertguard.api import create_app
from revertguard.models import DomainError
from revertguard.project_service import ProjectService
from revertguard.project_store import LocalProjectStore
from revertguard.projects import ProjectCreate, ReleaseCreate
from revertguard.store import Store


@pytest.fixture
def project_request():
    return ProjectCreate(
        id="payments-dev",
        name="Payments API",
        account_id="123456789012",
        connection={"kind": "lambda", "function_name": "payments-dev", "alias": "dev"},
        log_group="/aws/lambda/payments-dev",
        health_checks=[
            {"name": name, "expected": {"healthy": True}}
            for name in ["health", "business", "contract"]
        ],
        event_sources=[{"kind": "cloudwatch", "name": "payments-errors"}],
    )


@pytest.fixture
def projects(tmp_path):
    return ProjectService(
        LocalProjectStore(Store(str(tmp_path / "projects.sqlite3"))), mode="local"
    )


def test_immutable_release_version_and_owner_isolation(projects, project_request):
    a = projects.register(project_request, "alice")
    b = projects.register(project_request, "bob")
    release = projects.save_release(a.id, ReleaseCreate(label="Stable", version="8"), "alice")
    assert a.key != b.key
    assert projects.releases(a.id, "alice")[0].version == "8"
    assert projects.releases(b.id, "bob") == []
    with pytest.raises(DomainError, match="release was not found"):
        projects.select_healthy(b.id, release.id, "bob", b.revision)
    assert projects.select_healthy(a.id, release.id, "alice", 1).revision == 2
    with pytest.raises(DomainError, match="settings changed"):
        projects.select_healthy(a.id, release.id, "alice", 1)
    paused = projects.pause(a.id, "alice", 2)
    assert paused.status == "paused"
    assert projects.select_healthy(a.id, release.id, "alice", 3).status == "simulation"


def test_cloud_registration_never_grants_aws_access(tmp_path, project_request):
    projects = ProjectService(
        LocalProjectStore(Store(str(tmp_path / "cloud.sqlite3"))), mode="cloud"
    )
    project = projects.register(project_request, "alice")
    release = projects.save_release(project.id, ReleaseCreate(label="Stable", version="8"), "alice")
    with pytest.raises(DomainError) as denied:
        projects.select_healthy(project.id, release.id, "alice", 1)
    assert denied.value.code == "permissions_pending"
    assert projects.get(project.id, "alice").status == "pending_review"


@pytest.mark.parametrize(
    "patch",
    [
        {"id": "checkout-dev"},
        {"environment": "production"},
        {"connection": {"kind": "lambda", "function_name": "payments-dev", "alias": "prod"}},
        {"health_checks": [{"name": "health", "expected": {"access_token": "private"}}]},
        {
            "health_checks": [
                {
                    "name": "health",
                    "transport": "https",
                    "url": "http://169.254.169.254/",
                    "expected": {"ok": True},
                }
            ]
        },
        {"owner": "bob"},
        {
            "health_checks": [
                {"name": "health", "payload": {"action": "charge"}, "expected": {"healthy": True}}
            ]
        },
    ],
)
def test_connection_rejects_authority_and_credentials(project_request, patch):
    with pytest.raises(ValidationError):
        ProjectCreate.model_validate(project_request.model_dump() | patch)


def test_project_api_complete_owned_simulation(tmp_path, project_request):
    app = create_app(str(tmp_path / "api.sqlite3"), step_delay=0)
    with TestClient(app) as client:
        assert client.post("/api/projects", json=project_request.model_dump()).status_code == 401
        client.post("/api/local/session")
        assert client.post("/api/projects", json=project_request.model_dump()).status_code == 201
        release = client.post(
            "/api/projects/payments-dev/releases", json={"label": "Stable", "version": "8"}
        ).json()
        response = client.post(
            "/api/projects/payments-dev/healthy-release",
            json={"release_id": release["id"], "expected_revision": 1},
        )
        assert response.status_code == 200, response.text
        assert (
            client.get("/api/projects/payments-dev/recovery/targets").json()[0]["health"]
            == "healthy"
        )
        result = client.post("/api/projects/payments-dev/local/failure")
        assert result.status_code == 200, result.text
        incident_id = result.json()["incident_id"]
        path = f"/api/projects/payments-dev/recovery/incidents/{incident_id}"
        incident = client.get(path).json()
        assert incident["status"] == "awaiting_approval", incident
        assert incident["proposal"]["target_id"] == "payments-dev"
        assert incident["proposal"]["target_version"] == "8"
        assert client.get(f"/api/incidents/{incident_id}").status_code == 404
        response = client.post(
            path + "/decision",
            json={"decision": "approve", "action_hash": incident["proposal"]["action_hash"]},
            headers={"Idempotency-Key": "project-approval-once"},
        )
        assert response.status_code == 200, response.text
        assert client.get(path).json()["status"] == "verified"
        assert (
            client.get("/api/projects/payments-dev/recovery/targets").json()[0]["current_version"]
            == "8"
        )
        assert client.get("/api/targets").json()[0]["current_version"] == "13"
        before = client.get(path).json()
        assert (
            client.post(
                "/api/projects/payments-dev/pause", json={"expected_revision": 2}
            ).status_code
            == 200
        )
        assert client.get(path).json() == before
        assert client.get(path + "/events").json() == before["events"]
        row = client.get(
            "/api/dashboard/incidents", params={"project_id": "project:payments-dev"}
        ).json()["items"][0]
        assert row["href"] == f"/app/projects/payments-dev/workspace/incidents/{incident_id}"
        assert (
            client.post(
                path + "/decision",
                json={"decision": "approve", "action_hash": incident["proposal"]["action_hash"]},
                headers={"Idempotency-Key": "another-request-key"},
            ).status_code
            == 409
        )
        assert client.post("/api/projects/payments-dev/local/failure").status_code == 409


def test_saved_old_service_cannot_write_after_configuration_changes(projects, project_request):
    from revertguard.models import IncidentCreate
    from revertguard.project_local import LocalRecoveryFactory

    project = projects.register(project_request, "alice")
    release = projects.save_release(project.id, ReleaseCreate(label="Stable", version="8"), "alice")
    project = projects.select_healthy(project.id, release.id, "alice", 1)
    service = LocalRecoveryFactory(projects.store.store, projects)(project)
    projects.pause(project.id, "alice", 2)
    with pytest.raises(DomainError, match="configuration changed"):
        service.create_incident(
            IncidentCreate(target_id=project.id, description="Deployment failed"), "alice"
        )


def test_project_recovery_restart_requires_review_without_replaying_mutation(
    tmp_path, project_request
):
    from revertguard.models import DecisionCreate, IncidentCreate
    from revertguard.project_local import LocalRecoveryFactory

    path = str(tmp_path / "restart.sqlite3")
    app = create_app(path, step_delay=0)
    projects = app.state.projects
    project = projects.register(project_request, "local-operator")
    release = projects.save_release(
        project.id, ReleaseCreate(label="Stable", version="8"), project.owner
    )
    project = projects.select_healthy(project.id, release.id, project.owner, 1)
    service = LocalRecoveryFactory(app.state.service.store, projects)(project)
    incident = service.create_incident(
        IncidentCreate(target_id=project.id, description="Deployment failed"), project.owner
    )
    service.investigate(incident.id)
    incident = service.get_incident(incident.id, project.owner)
    service.decide(
        incident.id,
        project.owner,
        DecisionCreate(decision="approve", action_hash=incident.proposal.action_hash),
        "restart-decision-key",
    )
    with TestClient(create_app(path, step_delay=0)) as client:
        client.post("/api/local/session")
        result = client.get(f"/api/projects/{project.id}/recovery/incidents/{incident.id}")
        assert result.status_code == 200
        assert result.json()["status"] == "needs_review"
    with service.store.transaction() as db:
        assert db.execute("SELECT count(*) FROM mutations").fetchone()[0] == 0
