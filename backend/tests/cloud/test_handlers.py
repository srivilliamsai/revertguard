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


def test_lock_monitor_counts_only_configured_expired_and_legacy_locks(
    aws_store, monkeypatch, capsys
):
    locks = {
        "LOCK#checkout-dev": {"incident_id": "a", "lease_until": 1000},
        "PROJECTDATA#one#LOCK#app-dev": {"incident_id": "b", "lease_until": 1001},
        "PROJECTDATA#two#LOCK#other-dev": {"incident_id": "c"},
        "PROJECTDATA#three#LOCK#site-dev": {"kind": "deployment", "run_id": "ci-run-01"},
        "LOCK#outside": {"incident_id": "d", "lease_until": 1},
    }
    for key, lock in locks.items():
        aws_store.client.put_item(
            TableName=aws_store.table_name, Item=aws_store.encode({"pk": key} | lock)
        )
    keys = [key for key in locks if key != "LOCK#outside"]
    reader = Mock(wraps=aws_store.client)
    monkeypatch.setattr(handlers, "client", Mock(return_value=reader))
    monkeypatch.setattr(handlers, "time", lambda: 1000)
    monkeypatch.setenv("REVERTGUARD_TABLE_NAME", aws_store.table_name)
    monkeypatch.setenv("REVERTGUARD_RECOVERY_LOCK_KEYS", json.dumps(keys))

    handlers.recovery_lock_monitor_handler({"lock_keys": ["LOCK#outside"]}, None)

    assert json.loads(capsys.readouterr().out) == {
        "stale_recovery_locks": 2,
        "lock_keys": ["LOCK#checkout-dev", "PROJECTDATA#two#LOCK#other-dev"],
    }
    handlers.client.assert_called_once_with("dynamodb")
    assert [call[0] for call in reader.mock_calls] == ["get_item"] * len(keys)
    assert [call.kwargs["Key"]["pk"]["S"] for call in reader.get_item.call_args_list] == keys
    assert all(call.kwargs["ConsistentRead"] for call in reader.get_item.call_args_list)


def test_lock_monitor_emits_zero_when_idle(aws_store, monkeypatch, capsys):
    monkeypatch.setattr(handlers, "client", lambda _name: aws_store.client)
    monkeypatch.setenv("REVERTGUARD_TABLE_NAME", aws_store.table_name)
    monkeypatch.setenv("REVERTGUARD_RECOVERY_LOCK_KEYS", '["LOCK#checkout-dev"]')

    handlers.recovery_lock_monitor_handler({}, None)

    assert json.loads(capsys.readouterr().out) == {"stale_recovery_locks": 0, "lock_keys": []}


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
