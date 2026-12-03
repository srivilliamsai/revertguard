import copy
import json
from datetime import UTC, datetime
from unittest.mock import Mock

import pytest
from revertguard.cloud import handlers
from revertguard.cloud.service import CloudRecoveryService
from revertguard.failure_events import FailureBinding, ingest_failure, validate_failure_event
from revertguard.models import DomainError

from .test_boundaries import settings

OWNER = "a4087408-50d1-70d7-9e03-1f0c90f9fcce"
ALARM = "arn:aws:cloudwatch:us-east-1:123456789012:alarm:checkout-errors"
BINDING = FailureBinding("checkout-dev", OWNER, "123456789012", "us-east-1", (ALARM,))


def event_at(now=1000):
    timestamp = datetime.fromtimestamp(now, UTC).isoformat()
    return {
        "id": "event-0001",
        "source": "aws.cloudwatch",
        "detail-type": "CloudWatch Alarm State Change",
        "time": timestamp,
        "account": "123456789012",
        "region": "us-east-1",
        "resources": [ALARM],
        "detail": {
            "alarmName": "checkout-errors",
            "state": {"value": "ALARM", "timestamp": timestamp},
            "previousState": {"value": "OK"},
        },
    }


@pytest.mark.parametrize(
    "patch",
    [
        {"account": "999999999999"},
        {"region": "us-west-2"},
        {"source": "user.webhook"},
        {"resources": [ALARM, "arn:extra"]},
        {"resources": [ALARM + "-other"]},
        {"time": "1970-01-01T00:00:00Z"},
        {"time": "2099-01-01T00:00:00Z"},
        {"detail": {"alarmName": "checkout-errors", "state": {"value": "OK"}}},
        {"detail": {"alarmName": "wrong-alarm", "state": {"value": "ALARM"}}},
    ],
)
def test_failure_events_reject_wrong_scope_stale_and_nonfailures(patch):
    with pytest.raises(DomainError):
        validate_failure_event(event_at() | patch, BINDING, 1000)


def test_pipeline_failed_build_signal_requires_exact_pipeline_execution():
    arn = "arn:aws:codepipeline:us-east-1:123456789012:payments-dev"
    binding = FailureBinding("payments-dev", OWNER, "123456789012", "us-east-1", (arn,))
    event = event_at() | {
        "source": "aws.codepipeline",
        "detail-type": "CodePipeline Pipeline Execution State Change",
        "resources": [arn],
        "detail": {"pipeline": "payments-dev", "state": "FAILED", "execution-id": "run-123"},
    }
    signal = validate_failure_event(event, binding, 1000)
    assert "does not justify rolling back a healthy" in signal.description
    event["detail"]["state"] = "SUCCEEDED"
    with pytest.raises(DomainError):
        validate_failure_event(event, binding, 1000)


def test_receipt_budget_incident_and_investigation_job_commit_once(aws_store):
    target, investigator = Mock(), Mock()
    service = CloudRecoveryService(
        settings().model_copy(update={"run_limit": 1}),
        aws_store,
        target,
        Mock(),
        investigator,
        lambda: 1000,
        request_guardrails=Mock(),
    )
    event = event_at()
    first = ingest_failure(event, BINDING, service)
    duplicate = copy.deepcopy(event)
    duplicate["id"] = "redelivered-with-new-envelope-id"
    assert ingest_failure(duplicate, BINDING, service).id == first.id
    counter = aws_store.client.get_item(
        TableName=aws_store.table_name, Key=aws_store.encode({"pk": "BUDGET#BUILD"})
    )["Item"]
    assert aws_store.decode(counter)["count"] == 1
    assert aws_store.get(f"JOB#investigate#{first.id}")["kind"] == "investigate"
    assert aws_store.get(f"JOB#execute#{first.id}") is None
    with pytest.raises(DomainError) as limited:
        ingest_failure(event_at(999), BINDING, service)
    assert limited.value.code == "run_limit"
    assert aws_store.get(validate_failure_event(event_at(999), BINDING, 1000).receipt_key) is None
    assert len(aws_store.for_owner(OWNER)) == 1
    investigator.recommend.assert_not_called()
    target.snapshot.assert_not_called()


def test_failure_receiver_respects_owner_pause_without_consuming_allowance(aws_store, monkeypatch):
    recovery = CloudRecoveryService(
        settings(), aws_store, Mock(), Mock(), Mock(), lambda: 1000, request_guardrails=Mock()
    )
    monkeypatch.delenv("REVERTGUARD_PROJECT_KEY", raising=False)
    monkeypatch.setenv("REVERTGUARD_FAILURE_OWNER", OWNER)
    monkeypatch.setenv("REVERTGUARD_FAILURE_SOURCES", json.dumps([ALARM]))
    monkeypatch.setattr(handlers, "service", lambda: recovery)
    aws_store.client.put_item(
        TableName=aws_store.table_name,
        Item=aws_store.encode({"pk": "CONTROL#RECOVERY", "paused": True}),
    )
    assert handlers.failure_event_handler(event_at(), None) == {
        "ignored": True,
        "reason": "recovery_paused",
    }
    assert aws_store.get("BUDGET#BUILD") is None
    assert aws_store.for_owner(OWNER) == []
