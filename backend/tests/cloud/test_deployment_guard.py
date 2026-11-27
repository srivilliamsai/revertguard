from unittest.mock import Mock

import pytest
from revertguard.cloud.deployment_guard import DeploymentGuard
from revertguard.cloud.project_store import DynamoProjectStore, ProjectRecoveryStore
from revertguard.models import DomainError
from revertguard.projects import Project


def test_ci_guard_cannot_release_a_recovery_or_take_over_a_deployment(aws_store):
    project = Project(
        id="payments-dev",
        name="Payments",
        account_id="123456789012",
        connection={"kind": "ecs", "cluster": "development", "service": "payments-dev"},
        log_group="/development/payments",
        health_checks=[
            {
                "name": "health",
                "transport": "https",
                "url": "https://payments.example.com/health",
                "expected": {"healthy": True},
            }
        ],
        owner="alice",
        revision=1,
        created_at="2026-11-26T00:00:00+00:00",
        updated_at="2026-11-26T00:00:00+00:00",
        mode="cloud",
        status="active",
    )
    metadata = DynamoProjectStore(aws_store.table_name, aws_store.client)
    metadata.put_new(f"PROJECT#{project.key}", project.model_dump())
    scope = ProjectRecoveryStore(aws_store, project)
    guard = DeploymentGuard(scope, project)
    assert guard.acquire("pipeline-run-123")["acquired"]
    assert guard.acquire("pipeline-run-123")["acquired"]
    with pytest.raises(DomainError):
        guard.acquire("another-run-456")
    target = Mock()
    target.alias.return_value = {
        "FunctionVersion": "release8",
        "RevisionId": "revision8",
        "DeploymentReady": False,
    }
    with pytest.raises(DomainError):
        guard.release("pipeline-run-123", "release8", target)
    target.alias.return_value["DeploymentReady"] = True
    with pytest.raises(DomainError):
        guard.release("other-run-456", "release8", target)
    assert guard.release("pipeline-run-123", "release8", target)["released"]
    scope.transact(
        [
            {
                "Put": {
                    "TableName": scope.table_name,
                    "Item": scope.encode({"pk": guard.key, "incident_id": "approved-recovery"}),
                    "ConditionExpression": "attribute_not_exists(pk)",
                }
            }
        ]
    )
    with pytest.raises(DomainError):
        guard.release("pipeline-run-123", "release8", target)
    assert scope.get(guard.key)["incident_id"] == "approved-recovery"
