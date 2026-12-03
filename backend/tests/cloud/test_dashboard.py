"""SDK-mocked dashboard tests are not live AWS acceptance evidence."""

import json
from collections import Counter
from unittest.mock import Mock

import pytest
from revertguard.cloud.dashboard import CloudDashboardSource
from revertguard.dashboard import DashboardService
from revertguard.models import DomainError


def write(store, identity, owner="alice", **extra):
    row = {
        "id": identity,
        "owner": owner,
        "description": "Checkout error",
        "status": "blocked",
        "created_at": "2026-11-27T00:00:00+00:00",
        "updated_at": "2026-11-27T00:00:00+00:00",
        **extra,
    }
    store.put_new(f"INC#{identity}", row)


def test_cloud_dashboard_batches_strong_reads_and_rechecks_ownership(aws_store, monkeypatch):
    write(aws_store, "a")
    write(aws_store, "b", owner="bob")
    original = aws_store.client.batch_get_item
    calls = []

    def batch(**kwargs):
        calls.append(kwargs)
        return original(**kwargs)

    monkeypatch.setattr(aws_store.client, "batch_get_item", batch)
    records, more = aws_store.owner_records("alice", "0000", "9999")
    assert [row["id"] for row in records] == ["a"] and not more
    assert all(call["RequestItems"][aws_store.table_name]["ConsistentRead"] for call in calls)
    assert aws_store.batch_records(["INC#b"], "alice") == []


def test_cloud_dashboard_never_calls_target_or_recovery_controller(aws_store):
    write(aws_store, "a", origin="automatic", usage={"inputTokens": 10, "outputTokens": 2})
    service = Mock()
    view = DashboardService(
        CloudDashboardSource(aws_store, 10), service, mode="cloud", clock=lambda: 1795824001
    )
    result = view.view("alice")
    assert result.metrics.blocked == 1 and result.metrics.input_tokens == 10
    assert result.incidents[0].origin == "automatic"
    service.assert_not_called()
    service.deployment.assert_not_called()
    service.get_incident.assert_not_called()
    assert "alice" not in result.model_dump_json()


def test_dashboard_strongly_reads_each_required_record_once(aws_store, monkeypatch):
    write(aws_store, "recent")
    write(aws_store, "archive", created_at="2020-02-01")
    write(aws_store, "foreign", owner="bob")
    aws_store.put_new(
        "PROJECT#old",
        {"owner": "alice", "id": "old", "name": "Archive", "created_at": "2020-01-01"},
    )
    keys_read = Counter()
    original = aws_store.client.batch_get_item

    def batch(**kwargs):
        config = kwargs["RequestItems"][aws_store.table_name]
        assert config["ConsistentRead"]
        keys_read.update(row["pk"]["S"] for row in config["Keys"])
        return original(**kwargs)

    monkeypatch.setattr(aws_store.client, "batch_get_item", batch)
    source = CloudDashboardSource(aws_store, 10)
    result = source.read("alice", "2026-11-26", "2026-11-28")
    assert [row["id"] for row in result.incidents] == ["recent"]
    assert [row["id"] for row in result.projects] == ["old"]
    assert keys_read["INC#recent"] == keys_read["PROJECT#old"] == 1
    assert keys_read["INC#archive"] == keys_read["INC#foreign"] == 0
    keys_read.clear()
    result = source.read("alice", "0000", "2026-11-28")
    assert {row["id"] for row in result.incidents} == {"recent", "archive"}
    assert keys_read["INC#recent"] == keys_read["INC#archive"] == 1


def test_cloud_health_refresh_preserves_allowance_and_throttles(aws_store):
    from revertguard.models import Deployment

    service = Mock()
    service.deployment.return_value = Deployment(revision="known")
    view = DashboardService(CloudDashboardSource(aws_store, 10), service, mode="cloud")
    view.refresh_health("alice", "sandbox:checkout-dev")
    with pytest.raises(DomainError) as denied:
        view.refresh_health("alice", "sandbox:checkout-dev")
    assert denied.value.status == 429
    assert service.deployment.call_count == 1
    assert aws_store.get("BUDGET#BUILD") is None
    assert view.view("alice").projects[0].health_checked_at


def test_cloud_dashboard_bounds_history_and_reports_truncation(aws_store):
    for n in range(4):
        write(aws_store, str(n))
    rows, more = aws_store.owner_records("alice", "0000", "9999", limit=2)
    assert len(rows) == 2 and more


def test_unprocessed_dashboard_reads_do_not_silently_claim_complete_metrics(aws_store, monkeypatch):
    write(aws_store, "a")

    def busy(**kwargs):
        return {"UnprocessedKeys": kwargs["RequestItems"]}

    monkeypatch.setattr(aws_store.client, "batch_get_item", busy)
    with pytest.raises(DomainError) as denied:
        aws_store.owner_records("alice", "0000", "9999")
    assert denied.value.status == 503


def test_reporting_rejects_other_owner_and_changed_filter_cursor(aws_store):
    write(aws_store, "a")
    write(aws_store, "b")
    view = DashboardService(
        CloudDashboardSource(aws_store, 10), Mock(), mode="cloud", clock=lambda: 1795824001
    )
    page = view.page("alice", "7d", None, None, "", None, 1)
    assert page.next_cursor
    with pytest.raises(DomainError):
        view.page("bob", "7d", None, None, "", page.next_cursor, 1)
    assert not json.loads(view.report("bob", "7d", None, "json"))["incidents"]


def test_indexed_history_resumes_across_tied_timestamps_and_metadata(aws_store):
    for n in range(55):
        write(aws_store, f"{n:03}")
    aws_store.put_new(
        "PROJECT#old",
        {"owner": "alice", "id": "old", "name": "Archive", "created_at": "2020-01-01"},
    )
    aws_store.put_new(
        "PROJECTDATA#old#INC#archive",
        {
            "owner": "alice",
            "id": "archive",
            "created_at": "2020-02-01",
            "updated_at": "2020-02-01",
            "status": "verified",
            "usage": {"outputTokens": 0},
        },
    )
    write(aws_store, "other", owner="bob")
    service = DashboardService(
        CloudDashboardSource(aws_store, 10), Mock(), mode="cloud", clock=lambda: 1795824001
    )
    ids, cursor = [], None
    for _ in range(8):
        page = service.page("alice", "all", None, None, "", cursor, 10)
        ids.extend(row.id for row in page.items)
        cursor = page.next_cursor
        if not cursor:
            break
    assert len(ids) == len(set(ids)) == 56
    assert ids[-1] == "archive" and "other" not in ids
    archive = service.page("alice", "all", None, None, "Archive", None, 10).items[0]
    assert archive.href == "/app/projects/old/workspace/incidents/archive"
    assert archive.input_tokens is None and archive.output_tokens == 0
