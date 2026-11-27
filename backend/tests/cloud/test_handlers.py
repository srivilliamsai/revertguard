import json
from unittest.mock import Mock

from revertguard.cloud import handlers
from revertguard.cloud.preflight import check


def test_failed_queue_records_are_reported_without_replaying_successes():
    callback = Mock(side_effect=[None, TimeoutError()])
    event = {
        "Records": [
            {"messageId": name, "body": json.dumps({"kind": "execute", "incident_id": name})}
            for name in ("a", "b")
        ]
    }
    assert handlers.process_batch(event, "execute", callback) == {
        "batchItemFailures": [{"itemIdentifier": "b"}]
    }
    assert callback.call_count == 2


def test_wrong_queue_job_kind_never_reaches_executor():
    callback = Mock()
    event = {"Records": [{"messageId": "a", "body": '{"kind":"investigate","incident_id":"a"}'}]}
    assert handlers.process_batch(event, "execute", callback)["batchItemFailures"]
    callback.assert_not_called()


def test_dispatcher_ignores_other_rows_and_reports_delivery_failure(monkeypatch):
    sqs = Mock()
    sqs.send_message.side_effect = TimeoutError()
    monkeypatch.setattr(handlers, "client", lambda _service: sqs)
    monkeypatch.setenv("REVERTGUARD_EXECUTE_QUEUE", "test-queue")
    event = {
        "Records": [
            {
                "eventName": "INSERT",
                "dynamodb": {
                    "SequenceNumber": "10",
                    "NewImage": {
                        "pk": {"S": "JOB#execute#a"},
                        "record": {"S": '{"kind":"execute","incident_id":"a"}'},
                    },
                },
            },
            {"eventName": "MODIFY"},
            {"eventName": "INSERT", "dynamodb": {"NewImage": {"pk": {"S": "INC#a"}}}},
        ]
    }
    assert handlers.dispatcher_handler(event, None) == {
        "batchItemFailures": [{"itemIdentifier": "10"}]
    }
    assert sqs.send_message.call_count == 1


def test_aws_clients_disable_automatic_mutation_retries(monkeypatch):
    factory = Mock()
    monkeypatch.setattr(handlers.boto3, "client", factory)
    handlers.client("lambda")
    assert factory.call_args.kwargs["config"].retries == {"total_max_attempts": 1}


def test_readiness_with_no_credentials_never_creates_aws_clients():
    session = Mock()
    session.get_credentials.return_value = None
    assert check(session=session)["ready"] is False
    session.client.assert_not_called()


def test_readiness_rejects_root_identity_without_invoking_a_model():
    session = Mock()
    session.client.return_value.get_caller_identity.return_value = {
        "Arn": "arn:aws:iam::123456789012:root"
    }
    assert check(session=session)["ready"] is False
    assert session.client.call_count == 1
