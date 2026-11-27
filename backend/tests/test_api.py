import secrets

import pytest
from fastapi.testclient import TestClient
from revertguard.api import COOKIE, create_app


@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(str(tmp_path / "api.sqlite3"), step_delay=0)) as client:
        yield client


def login(client):
    assert client.post("/api/local/session").status_code == 200


def incident(client):
    response = client.post(
        "/api/incidents", json={"description": "The new checkout deployment fails."}
    )
    assert response.status_code == 202
    return client.get(f"/api/incidents/{response.json()['id']}").json()


def test_private_routes_require_session(client):
    for route in ["/api/targets", "/api/incidents", "/api/stats", "/api/session"]:
        assert client.get(route).status_code == 401


def test_cookie_is_http_only_and_same_site(client):
    response = client.post("/api/local/session")
    assert "HttpOnly" in response.headers["set-cookie"]
    assert "SameSite=strict" in response.headers["set-cookie"]
    assert COOKIE in response.cookies


def test_end_to_end_api_approval(client):
    login(client)
    item = incident(client)
    assert item["status"] == "awaiting_approval"
    response = client.post(
        f"/api/incidents/{item['id']}/decision",
        json={"decision": "approve", "action_hash": item["proposal"]["action_hash"]},
        headers={"Idempotency-Key": secrets.token_hex(16)},
    )
    assert response.status_code == 200
    result = client.get(f"/api/incidents/{item['id']}").json()
    assert result["status"] == "verified"
    assert client.get("/api/targets").json()[0]["current_version"] == "12"


def test_api_rejects_configuration_overrides(client):
    login(client)
    for field in ["tools", "model", "guardrails", "owner", "role"]:
        response = client.post(
            "/api/incidents", json={"description": "Investigate checkout.", field: "override"}
        )
        assert response.status_code == 422


def test_production_target_denied(client):
    login(client)
    response = client.post(
        "/api/incidents", json={"description": "Investigate checkout.", "target_id": "production"}
    )
    assert response.status_code == 403


def test_expired_local_drill(client):
    login(client)
    item = incident(client)
    response = client.post(f"/api/local/incidents/{item['id']}/expire")
    assert response.json()["status"] == "expired"


def test_unknown_incident_and_foreign_ownership(client):
    login(client)
    item = incident(client)
    token = client.app.state.service.create_session("other-operator")
    client.cookies.set(COOKIE, token, domain="testserver.local", path="/api")
    assert client.get(f"/api/incidents/{item['id']}").status_code == 404
    assert client.get("/api/incidents/does-not-exist").status_code == 404


def test_cross_site_mutations_rejected(client):
    assert (
        client.post(
            "/api/local/session", headers={"Origin": "https://untrusted.example"}
        ).status_code
        == 403
    )


def test_invalid_host_rejected(client):
    assert client.get("/api/health", headers={"Host": "untrusted.example"}).status_code == 400


def test_local_build_refuses_cloud_mode(tmp_path, monkeypatch):
    monkeypatch.setenv("REVERTGUARD_MODE", "aws")
    with pytest.raises(RuntimeError, match="local simulation"):
        create_app(str(tmp_path / "no-cloud.sqlite3"))


def test_health_is_explicitly_local(client):
    assert client.get("/api/health").json()["aws_connected"] is False


def test_blank_description_is_rejected(client):
    login(client)
    assert client.post("/api/incidents", json={"description": "      "}).status_code == 422


def test_server_rejects_invalid_idempotency_keys(client):
    login(client)
    item = incident(client)
    response = client.post(
        f"/api/incidents/{item['id']}/decision",
        json={"decision": "approve", "action_hash": item["proposal"]["action_hash"]},
        headers={"Idempotency-Key": "short"},
    )
    assert response.status_code == 400
