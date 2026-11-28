"""The dashboard observes stored state; it never runs the recovery controller."""

import json
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from revertguard.api import create_app


@pytest.fixture
def dashboard(tmp_path):
    app = create_app(str(tmp_path / "dashboard.sqlite3"), step_delay=0)
    with TestClient(app) as client:
        client.post("/api/local/session")
        yield client, app.state.service


def record(service, identity="a" * 32, owner="local-operator", status="verified", **extra):
    now = datetime.now(UTC).isoformat()
    data = {
        "id": identity,
        "owner": owner,
        "description": "Checkout investigation",
        "scenario": "regression",
        "status": status,
        "created_at": now,
        "updated_at": now,
        "events": [],
        **extra,
    }
    with service.store.transaction() as db:
        service.store.save(db, "incidents", identity, data)
    return data


def test_dashboard_requires_session_and_does_not_run_controller(dashboard, monkeypatch):
    client, service = dashboard

    def unexpected(*_args, **_kwargs):
        pytest.fail("A dashboard read must not probe or reconcile")

    monkeypatch.setattr(service, "get_incident", unexpected)
    monkeypatch.setattr(service, "deployment", unexpected)
    record(service)
    data = client.get("/api/dashboard").json()
    assert data["metrics"]["verified"] == 1
    assert data["mode"] == "local"
    assert data["coverage"]["truncated"] is False
    client.cookies.clear()
    assert client.get("/api/dashboard").status_code == 401
    assert client.get("/api/dashboard/incidents").status_code == 401


def test_owner_isolation_and_legacy_unknown_metrics(dashboard):
    client, service = dashboard
    record(service)
    record(service, "b" * 32, owner="other-person")
    data = client.get("/api/dashboard").json()
    assert data["metrics"]["investigations"] == 1
    assert data["metrics"]["recovery_seconds"] is None
    assert data["metrics"]["input_tokens"] is None
    assert data["incidents"][0]["origin"] == "unknown"
    assert "other-person" not in json.dumps(data) and '"owner"' not in json.dumps(data)


def test_expired_proposal_is_displayed_without_writing_or_authorizing(dashboard):
    client, service = dashboard
    record(service, status="awaiting_approval", proposal={"expires_at": 1})
    data = client.get("/api/dashboard").json()
    assert data["metrics"]["awaiting_approval"] == 0
    assert data["incidents"][0]["status"] == "expired"
    with service.store.transaction() as db:
        assert service.store.load(db, "incidents", "a" * 32)["status"] == "awaiting_approval"


def test_pagination_filters_and_cursors_are_bound_to_query(dashboard):
    client, service = dashboard
    for n in range(4):
        record(service, f"{n:032x}", status="blocked" if n == 0 else "verified")
    first = client.get("/api/dashboard/incidents?limit=2").json()
    assert len(first["items"]) == 2 and first["next_cursor"]
    second = client.get(
        "/api/dashboard/incidents", params={"limit": 2, "cursor": first["next_cursor"]}
    ).json()
    assert not ({r["id"] for r in first["items"]} & {r["id"] for r in second["items"]})
    assert (
        client.get("/api/dashboard/incidents?status=blocked").json()["items"][0]["status"]
        == "blocked"
    )
    assert (
        client.get(
            "/api/dashboard/incidents", params={"status": "blocked", "cursor": first["next_cursor"]}
        ).status_code
        == 400
    )
    assert client.get("/api/dashboard?range=forever").status_code == 422


def test_export_uses_allowlist_and_omits_description_evidence_and_credentials(dashboard):
    client, service = dashboard
    record(
        service,
        description="private.person@example.com AWS_SECRET_ACCESS_KEY=do-not-export",
        evidence=[{"content": "a private application log"}],
    )
    report = client.get("/api/dashboard/report").text
    assert "private.person" not in report and "do-not-export" not in report
    assert "application log" not in report and "description" not in report
    csv = client.get("/api/dashboard/report?format=csv")
    assert csv.status_code == 200 and "text/csv" in csv.headers["content-type"]
    assert "verified" in csv.text


def test_health_refresh_is_explicit_and_throttled(dashboard, monkeypatch):
    client, service = dashboard
    calls = []
    original = service.deployment

    def snapshot():
        calls.append(True)
        return original()

    monkeypatch.setattr(service, "deployment", snapshot)
    client.get("/api/dashboard")
    assert not calls
    assert (
        client.post(
            "/api/dashboard/health-refresh", json={"project_id": "sandbox:checkout-dev"}
        ).status_code
        == 200
    )
    assert len(calls) == 1
    second = client.post(
        "/api/dashboard/health-refresh", json={"project_id": "sandbox:checkout-dev"}
    )
    assert second.status_code == 429 and second.headers["retry-after"]
    assert len(calls) == 1
    data = client.get("/api/dashboard").json()
    assert data["projects"][0]["health_checked_at"]


def test_history_reaches_older_records_across_snapshot_limit_and_dates(dashboard):
    client, service = dashboard
    common = record(service, "0" * 32)
    with service.store.transaction() as db:
        for n in range(1, 502):
            identity = f"{n:032x}"
            service.store.save(db, "incidents", identity, common | {"id": identity})
    record(
        service, "archive", created_at="2021-01-01T00:00:00+00:00", description="Archived checkout"
    )
    record(service, "private", owner="someone-else", description="Archived checkout")
    assert client.get("/api/dashboard").json()["coverage"]["truncated"]
    params = {"range": "all", "limit": 100}
    ids = []
    while True:
        data = client.get("/api/dashboard/incidents", params=params).json()
        ids.extend(row["id"] for row in data["items"])
        if not data["next_cursor"]:
            break
        params["cursor"] = data["next_cursor"]
    assert ids == [f"{n:032x}" for n in range(501, -1, -1)] + ["archive"]
    params = {"range": "all", "q": "Archived"}
    result = client.get("/api/dashboard/incidents", params=params).json()
    while result["next_cursor"] and not result["items"]:
        result = client.get(
            "/api/dashboard/incidents", params=params | {"cursor": result["next_cursor"]}
        ).json()
    assert [row["id"] for row in result["items"]] == ["archive"]
    assert client.get("/api/dashboard/report?range=all").status_code == 422
