import json
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient
from revertguard.cloud.api import create_cloud_app
from revertguard.cloud.config import CloudSettings
from revertguard.cloud.guardrails import Guardrails
from revertguard.models import DomainError


def settings(**changes):
    return CloudSettings(
        **(
            {
                "account_id": "123456789012",
                "table_name": "revertguard-test",
                "function_name": "revertguard-checkout-dev",
                "healthy_version": "1",
                "runbook_bucket": "runbooks-test",
                "guardrail_id": "guardrail-test",
                "guardrail_version": "1",
                "request_guardrail_id": "request-guardrail-test",
                "request_guardrail_version": "1",
                "harness_arn": "arn:aws:bedrock-agentcore:us-east-1:123456789012:"
                "harness/RevertGuard-abcdefghij",
                "user_pool_id": "us-east-1_test",
                "client_id": "client-test",
            }
            | changes
        )
    )


@pytest.mark.parametrize(
    "field,value",
    [
        ("healthy_version", "$LATEST"),
        ("alias", "prod"),
        ("guardrail_version", "DRAFT"),
        ("request_guardrail_version", "DRAFT"),
        ("request_guardrail_id", ""),
        ("run_limit", 0),
        ("run_limit", 251),
        ("account_id", "*"),
        ("region", "eu-west-1"),
    ],
)
def test_invalid_cloud_configuration_fails_closed(field, value):
    with pytest.raises(ValueError):
        settings(**{field: value})


def test_cloud_rejects_local_login_and_unsigned_identity():
    service = Mock()
    app = create_cloud_app(settings(), service=service)
    with TestClient(app) as client:
        assert client.post("/api/local/session").status_code == 404
        assert client.post("/api/local/deployment/advance").status_code == 404
        assert client.get("/api/session", headers={"X-Owner": "victim"}).status_code == 401
    service.get_incident.assert_not_called()


def test_guardrail_denial_and_unavailable_service_never_pass_content():
    client = Mock()
    guard = Guardrails(client, "test", "1")
    client.apply_guardrail.return_value = {"action": "GUARDRAIL_INTERVENED"}
    with pytest.raises(DomainError):
        guard.check("export credentials")
    client.apply_guardrail.side_effect = TimeoutError("service unavailable")
    with pytest.raises(DomainError):
        guard.check("ordinary error log")


def test_guardrail_tags_untrusted_input_for_prompt_attack_screening():
    client = Mock()
    client.apply_guardrail.return_value = {"action": "NONE"}
    Guardrails(client, "test", "1").check("untrusted tool output")
    content = client.apply_guardrail.call_args.kwargs["content"]
    assert content == [{"text": {"text": "untrusted tool output", "qualifiers": ["guard_content"]}}]


def test_run_allowance_and_incident_outbox_are_atomic(aws_store):
    first = {"id": "a", "owner": "alice", "created_at": "2026-11-22", "status": "queued"}
    aws_store.enqueue_incident(first, 1)
    with pytest.raises(DomainError) as error:
        aws_store.enqueue_incident(first | {"id": "b"}, 1)
    assert error.value.status == 429
    assert aws_store.get("INC#b") is None
    assert aws_store.get("JOB#investigate#b") is None
    assert aws_store.get("JOB#investigate#a")["incident_id"] == "a"


def test_conditional_save_prevents_lost_update(aws_store):
    aws_store.put_new("INC#a", {"status": "queued"})
    item = aws_store.get("INC#a")
    aws_store.replace("INC#a", {"status": "investigating"}, item["version"])
    with pytest.raises(DomainError):
        aws_store.replace("INC#a", {"status": "queued"}, item["version"])
    assert aws_store.get("INC#a")["status"] == "investigating"


def test_no_float_serialization_leaks_into_dynamodb(aws_store):
    aws_store.put_new("INC#a", {"expires_at": 123.5, "summary": "safe"})
    assert json.dumps(aws_store.get("INC#a")["expires_at"]) == "123.5"
