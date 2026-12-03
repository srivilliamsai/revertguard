import io
import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from revertguard.cloud.api import CloudIncidentCreate
from revertguard.cloud.connections import CloudProjectFactory
from revertguard.cloud.project_store import DynamoProjectStore, ProjectRecoveryStore
from revertguard.cloud.service import CloudRecoveryService
from revertguard.models import DecisionCreate, Deployment, DomainError, Evidence, Recommendation
from revertguard.project_service import ProjectService
from revertguard.projects import ProjectCreate, ReleaseCreate, connection_digest

from .test_boundaries import settings


def test_project_storage_preserves_release_version_and_namespaces_actions(aws_store):
    metadata = DynamoProjectStore(aws_store.table_name, aws_store.client)
    project_service = ProjectService(metadata, mode="cloud")
    request = ProjectCreate(
        id="payments-dev",
        name="Payments",
        account_id="123456789012",
        connection={"kind": "lambda", "function_name": "payments-dev", "alias": "dev"},
        log_group="/aws/lambda/payments-dev",
        health_checks=[
            {"name": name, "expected": {"healthy": True}}
            for name in ["health", "business", "contract"]
        ],
    )
    project = project_service.register(request, "alice")
    release = project_service.save_release(
        project.id, ReleaseCreate(label="Healthy", version="8"), "alice"
    )
    assert project_service.release(project, release.id).version == "8"
    adapter = Mock()
    adapter.checks.return_value = [
        {"name": check.name, "passed": True, "version": "8"} for check in project.health_checks
    ]
    project_service.approved[project.key] = {"configuration_sha256": connection_digest(project)}
    project_service.adapter_factory = lambda p, r: adapter
    project = project_service.select_healthy(project.id, release.id, "alice", 1)
    scope = ProjectRecoveryStore(aws_store, project)
    config = SimpleNamespace(
        **(
            settings().model_dump()
            | {
                "project_key": project.key,
                "project_revision": project.revision,
                "target_id": project.id,
                "function_name": "payments-dev",
                "healthy_version": "8",
            }
        )
    )
    deployment = Deployment(
        target_id=project.id,
        name=project.name,
        function_name="payments-dev",
        current_version="9",
        healthy_version="8",
        revision="revision9",
    )
    target = Mock()
    target.project = project
    target.snapshot.side_effect = lambda: deployment.model_copy()
    target.alias.side_effect = lambda: {
        "FunctionVersion": deployment.current_version,
        "RevisionId": deployment.revision,
    }
    target.control_checks.return_value = adapter.checks.return_value
    target.checks.return_value = adapter.checks.return_value
    target.evidence.return_value = [
        Evidence(id=name, title=name, source="AWS", content="bounded evidence")
        for name in ["deployment", "errors", "runbook"]
    ]
    investigator = Mock()
    investigator.usage = {}
    investigator.recommend.return_value = Recommendation(
        action="rollback",
        target_version="8",
        summary="Deployment regression",
        evidence_ids=["deployment", "errors", "runbook"],
    )
    service = CloudRecoveryService(
        config, scope, target, Mock(), investigator, lambda: 1000, request_guardrails=Mock()
    )
    request = CloudIncidentCreate(target_id=project.id, description="Deployment failed")
    key = "unique-investigation-key"
    item = service.create_incident(request, "alice", idempotency_key=key)
    assert service.create_incident(request, "alice", idempotency_key=key).id == item.id
    with pytest.raises(DomainError) as payload_mismatch:
        service.create_incident(
            request.model_copy(update={"description": "Another deployment issue"}),
            "alice",
            idempotency_key=key,
        )
    assert payload_mismatch.value.code == "idempotency_conflict"
    assert aws_store.get("BUDGET#BUILD")["count"] == 1
    service.investigate(item.id)
    item = service.get_incident(item.id, "alice")
    assert item.status == "awaiting_approval"
    assert aws_store.get(f"INC#{item.id}") is None
    assert aws_store.get(f"PROJECTDATA#{project.key}#INC#{item.id}")["project_revision"] == 2
    assert aws_store.for_owner("alice") == []
    with pytest.raises(DomainError):
        service.decide(
            item.id,
            "bob",
            DecisionCreate(decision="approve", action_hash=item.proposal.action_hash),
            "unique-request-key",
        )
    service.decide(
        item.id,
        "alice",
        DecisionCreate(decision="approve", action_hash=item.proposal.action_hash),
        "unique-request-key",
    )
    with pytest.raises(DomainError):
        project_service.pause(project.id, "alice", 2)
    assert scope.get(f"JOB#execute#{item.id}")["project_key"] == project.key

    def rollback(proposal, *, before_dispatch):
        before_dispatch()
        deployment.current_version = "8"
        deployment.revision = "revision8"
        deployment.health = "healthy"
        return target.alias()

    target.rollback.side_effect = rollback
    service.execute(item.id)
    service.execute(item.id)
    assert service.get_incident(item.id, "alice").status == "verified"
    assert scope.get(f"CLAIM#{item.proposal.id}")["incident_id"] == item.id
    assert aws_store.get(f"CLAIM#{item.proposal.id}") is None
    assert target.rollback.call_count == 1
    assert not metadata.project_busy(project.key)
    paused = project_service.pause(project.id, "alice", 2)
    assert paused.status == "paused"
    assert metadata.recorded_incident(paused, item.id).status == "verified"
    with pytest.raises(DomainError):
        metadata.recorded_incident(paused.model_copy(update={"owner": "bob"}), item.id)
    with pytest.raises(DomainError):
        service.create_incident(
            CloudIncidentCreate(target_id=project.id, description="A new deployment failed"),
            "alice",
        )


def test_reviewed_factory_activates_exact_release_and_keeps_native_tools_read_only(aws_store):
    metadata = DynamoProjectStore(aws_store.table_name, aws_store.client)
    registration = ProjectService(metadata, mode="cloud")
    request = ProjectCreate(
        id="payments-dev",
        name="Payments",
        account_id="123456789012",
        connection={"kind": "lambda", "function_name": "payments-dev", "alias": "dev"},
        log_group="/aws/lambda/payments-dev",
        health_checks=[
            {"name": name, "expected": {"healthy": True}}
            for name in ["checkout", "pricing", "contract"]
        ],
    )
    project = registration.register(request, "alice")
    release = registration.save_release(
        project.id, ReleaseCreate(label="Stable", version="8"), "alice"
    )
    sdk = Mock()
    sdk.get_alias.return_value = {"FunctionVersion": "8", "RevisionId": "revision8"}
    sdk.invoke.side_effect = lambda **kwargs: {
        "ExecutedVersion": "8",
        "Payload": io.BytesIO(json.dumps({"healthy": True, "version": "8"}).encode()),
    }
    clients = {
        "dynamodb": aws_store.client,
        "lambda": sdk,
        "s3": Mock(),
        "logs": Mock(),
        "bedrock-runtime": Mock(),
        "bedrock-agentcore": Mock(),
    }
    binding = {
        project.key: {
            "configuration_sha256": connection_digest(project),
            "release_ids": [release.id],
            "harness_arn": (
                "arn:aws:bedrock-agentcore:us-east-1:123456789012:"
                "harness/RevertGuard_Project_example-123"
            ),
        }
    }
    factory = CloudProjectFactory(
        settings().model_copy(update={"table_name": aws_store.table_name}),
        lambda name: clients[name],
        binding,
    )
    project = factory.projects.select_healthy(project.id, release.id, "alice", 1)
    assert project.status == "active"
    assert factory.by_key(project.key).healthy_release_id == release.id
    recovery = factory(project)
    assert recovery.deployment().target_id == project.id
    item = recovery.create_incident(
        CloudIncidentCreate(target_id=project.id, description="Check deployment health"), "alice"
    )
    assert (
        aws_store.get(f"PROJECTDATA#{project.key}#JOB#investigate#{item.id}")["project_key"]
        == project.key
    )
    clients["bedrock-agentcore"].invoke_harness.assert_not_called()
    tools = CloudProjectFactory(
        SimpleNamespace(
            account_id="123456789012", region="us-east-1", table_name=aws_store.table_name
        ),
        lambda name: clients[name],
        binding,
        read_only=True,
    )
    assert tools.adapter(tools.by_key(project.key)).snapshot().current_version == "8"
    with pytest.raises(DomainError) as denied:
        tools(project)
    assert denied.value.code == "read_only_tools"
    with pytest.raises(DomainError):
        factory.by_key("0" * 32)
