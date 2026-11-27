import pytest
from fastapi.testclient import TestClient
from revertguard.api import create_app
from revertguard.models import DecisionCreate, IncidentCreate


def investigate(service, *, owner="operator", scenario="healthy"):
    incident = service.create_incident(
        IncidentCreate(description="Review checkout service health.", scenario=scenario), owner
    )
    service.investigate(incident.id)
    return service.get_incident(incident.id, owner)


def test_stats_include_recoveries_older_than_the_history_limit(service):
    recovered = investigate(service, scenario="regression")
    service.decide(
        recovered.id,
        "operator",
        DecisionCreate(decision="approve", action_hash=recovered.proposal.action_hash),
        "review-regression-approval",
    )
    service.execute(recovered.id)
    for _ in range(100):
        investigate(service)

    assert len(service.list_incidents("operator")) == 100
    assert service.stats("operator") == {
        "investigations": 101,
        "pending_approvals": 0,
        "verified_recoveries": 1,
        "blocked": 0,
    }


def test_history_limit_is_applied_after_owner_filtering(service):
    owned = investigate(service)
    for _ in range(100):
        investigate(service, owner="other-operator")

    assert [incident.id for incident in service.list_incidents("operator")] == [owned.id]
    assert service.stats("operator")["investigations"] == 1
    assert service.stats("other-operator")["investigations"] == 100


@pytest.mark.parametrize("invalidation", ["stale", "expired"])
def test_stats_refresh_pending_proposals_outside_the_history_page(service, invalidation):
    pending = investigate(service, scenario="regression")
    for _ in range(100):
        investigate(service)
    if invalidation == "expired":
        service.clock = lambda: pending.proposal.expires_at + 1

    stats = service.stats("operator")
    assert stats["investigations"] == 101
    assert stats["pending_approvals"] == 0
    assert stats["blocked"] == (1 if invalidation == "stale" else 0)
    result = service.get_incident(pending.id, "operator")
    assert result.status == ("blocked" if invalidation == "stale" else "expired")
    invalidations = [event for event in result.events if event.title == "Proposal invalidated"]
    assert len(invalidations) == 1
    service.stats("operator")
    assert len(service.get_incident(pending.id, "operator").events) == len(result.events)


@pytest.mark.parametrize("origin", ["http://127.0.0.1:4173", "http://localhost:4173"])
def test_production_preview_origin_supports_the_operator_workflow(tmp_path, origin):
    with TestClient(create_app(str(tmp_path / "preview.sqlite3"), step_delay=0)) as client:
        headers = {"Origin": origin}
        assert client.post("/api/local/session", headers=headers).status_code == 200
        created = client.post(
            "/api/incidents",
            json={"description": "Checkout is failing after the latest deployment."},
            headers=headers,
        )
        assert created.status_code == 202
        incident_id = created.json()["id"]
        incident = client.get(f"/api/incidents/{incident_id}").json()
        decision = client.post(
            f"/api/incidents/{incident_id}/decision",
            json={"decision": "approve", "action_hash": incident["proposal"]["action_hash"]},
            headers={**headers, "Idempotency-Key": "preview-regression-approval"},
        )
        assert decision.status_code == 200
        assert client.get(f"/api/incidents/{incident_id}").json()["status"] == "verified"
        assert client.delete("/api/session", headers=headers).status_code == 200
