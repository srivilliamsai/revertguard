"""Observe the real local HTTP API with a fixed clock and repeatable generated IDs."""

import itertools
import json
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from revertguard.api import create_app

pytestmark = pytest.mark.characterization
BASELINES = Path(__file__).parent / "baselines"
NOW = datetime(2026, 11, 22, 9, tzinfo=UTC).timestamp()
DESCRIPTION = "Checkout is returning errors after the latest deployment."
REQUEST_KEY = "characterization-request-0001"


@pytest.fixture
def observed_client(tmp_path, monkeypatch):
    monkeypatch.setenv("REVERTGUARD_MODE", "local")
    sequence = itertools.count(1)
    monkeypatch.setattr(
        "revertguard.service.uuid.uuid4",
        lambda: UUID(f"{next(sequence):08x}-0000-4000-8000-000000000000"),
    )
    app = create_app(str(tmp_path / "characterization.sqlite3"), step_delay=0)
    app.state.service.clock = lambda: NOW
    with TestClient(app) as client:
        yield client


@pytest.fixture
def baseline(request):
    def compare(name, observation):
        path = BASELINES / f"{name}.json"
        if request.config.getoption("--update-characterization"):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(observation, indent=2, ensure_ascii=False) + "\n")
            return
        assert path.exists(), f"Missing reviewed characterization baseline: {path.name}"
        assert observation == json.loads(path.read_text())

    return compare


def response_observation(response):
    return {"status": response.status_code, "body": response.json()}


def submit(client, scenario="regression"):
    assert client.post("/api/local/session").status_code == 200
    created = client.post("/api/incidents", json={"description": DESCRIPTION, "scenario": scenario})
    assert created.status_code == 202
    incident_id = created.json()["id"]
    investigated = client.get(f"/api/incidents/{incident_id}")
    return incident_id, {
        "submitted": response_observation(created),
        "investigated": response_observation(investigated),
    }


def final_observation(client, incident_id):
    return {
        "incident": response_observation(client.get(f"/api/incidents/{incident_id}")),
        "targets": response_observation(client.get("/api/targets")),
        "stats": response_observation(client.get("/api/stats")),
        "events": response_observation(client.get(f"/api/incidents/{incident_id}/events")),
    }


@pytest.mark.parametrize("scenario", ["regression", "injection", "healthy", "dependency"])
def test_investigation_response_baseline(observed_client, baseline, scenario):
    incident_id, observation = submit(observed_client, scenario)
    observation.update(final_observation(observed_client, incident_id))
    baseline(f"investigation-{scenario}", observation)


@pytest.mark.parametrize("outcome", ["approved", "rejected", "expired", "stale", "repeated"])
def test_decision_response_baseline(observed_client, baseline, outcome):
    client = observed_client
    incident_id, observation = submit(client)
    action_hash = observation["investigated"]["body"]["proposal"]["action_hash"]
    if outcome == "expired":
        observation["changed_state"] = response_observation(
            client.post(f"/api/local/incidents/{incident_id}/expire")
        )
    elif outcome == "stale":
        observation["changed_state"] = response_observation(
            client.post("/api/local/deployment/advance")
        )
    payload = {
        "decision": "reject" if outcome == "rejected" else "approve",
        "action_hash": action_hash,
    }
    path = f"/api/incidents/{incident_id}/decision"
    observation["decision"] = response_observation(
        client.post(path, json=payload, headers={"Idempotency-Key": REQUEST_KEY})
    )
    if outcome == "repeated":
        observation["same_request"] = response_observation(
            client.post(path, json=payload, headers={"Idempotency-Key": REQUEST_KEY})
        )
        observation["different_request"] = response_observation(
            client.post(path, json=payload, headers={"Idempotency-Key": REQUEST_KEY + "-new"})
        )
    observation.update(final_observation(client, incident_id))
    baseline(f"decision-{outcome}", observation)


def test_session_and_auth_response_baseline(observed_client, baseline):
    client = observed_client
    observation = {
        "health": response_observation(client.get("/api/health")),
        "anonymous_session": response_observation(client.get("/api/session")),
        "anonymous_targets": response_observation(client.get("/api/targets")),
        "anonymous_incidents": response_observation(client.get("/api/incidents")),
    }
    signed_in = client.post("/api/local/session")
    observation["signed_in"] = response_observation(signed_in)
    # Record policy attributes, never the random session cookie value.
    observation["cookie_attributes"] = [
        attribute.strip() for attribute in signed_in.headers["set-cookie"].split(";")[1:]
    ]
    observation["session"] = response_observation(client.get("/api/session"))
    observation["signed_out"] = response_observation(client.delete("/api/session"))
    observation["session_after_sign_out"] = response_observation(client.get("/api/session"))
    baseline("session", observation)


def test_validation_response_baseline(observed_client, baseline):
    client = observed_client
    assert client.post("/api/local/session").status_code == 200
    requests = {
        "blank_description": {"description": "     "},
        "unknown_field": {"description": DESCRIPTION, "model_id": "caller-override"},
        "wrong_target": {"description": DESCRIPTION, "target_id": "checkout-prod"},
        "unknown_scenario": {"description": DESCRIPTION, "scenario": "unrecognized"},
    }
    observation = {
        name: response_observation(client.post("/api/incidents", json=body))
        for name, body in requests.items()
    }
    observation["targets"] = response_observation(client.get("/api/targets"))
    observation["stats"] = response_observation(client.get("/api/stats"))
    baseline("validation", observation)
