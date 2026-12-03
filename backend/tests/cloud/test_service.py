import json
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Lock
from unittest.mock import Mock

import pytest
from botocore.exceptions import BotoCoreError
from revertguard.cloud.api import CloudIncidentCreate
from revertguard.cloud.contracts import proposal_hash
from revertguard.cloud.service import CloudRecoveryService
from revertguard.cloud.store import RECOVERY_CONTROL_KEY
from revertguard.models import (
    DecisionCreate,
    Deployment,
    DomainError,
    Evidence,
    Proposal,
    Recommendation,
)

from .test_boundaries import settings


@pytest.fixture
def recovery(aws_store):
    clock = [1000.0]
    deployment = Deployment(
        function_name="revertguard-checkout-dev",
        current_version="2",
        healthy_version="1",
        revision="revision-2",
    )
    target = Mock()
    target.snapshot.side_effect = lambda: deployment.model_copy()
    target.alias.side_effect = lambda: {
        "FunctionVersion": deployment.current_version,
        "RevisionId": deployment.revision,
    }
    target.checks.side_effect = lambda qualifier: [
        {
            "name": name,
            "passed": qualifier == "1" or deployment.current_version == "1",
            "version": "1",
        }
        for name in ("checkout", "pricing", "contract")
    ]
    target.evidence.return_value = [
        Evidence(id=i, title=i, source="AWS", content="bounded evidence")
        for i in ("deployment", "errors", "runbook")
    ]

    def rollback(proposal, *, before_dispatch):
        before_dispatch()
        deployment.current_version = proposal.target_version
        deployment.revision = "revision-3"
        deployment.health = "healthy"
        return target.alias()

    target.rollback.side_effect = rollback
    investigator = Mock()
    investigator.usage = {"inputTokens": 10, "outputTokens": 20}
    investigator.recommend.return_value = Recommendation(
        action="rollback",
        target_version="1",
        summary="A development regression was found.",
        evidence_ids=["deployment", "errors", "runbook"],
    )
    service = CloudRecoveryService(
        settings(),
        aws_store,
        target,
        Mock(),
        investigator,
        lambda: clock[0],
        request_guardrails=Mock(),
    )
    return service, target, clock, deployment


def investigated(service, owner="alice"):
    item = service.create_incident(
        CloudIncidentCreate(description="Checkout fails after deployment"), owner
    )
    service.investigate(item.id)
    return service.get_incident(item.id, owner)


def approve(service, incident):
    return service.decide(
        incident.id,
        incident.owner,
        DecisionCreate(decision="approve", action_hash=incident.proposal.action_hash),
        "unique-decision-key",
    )


def set_recovery_pause(store, paused):
    store.client.update_item(
        TableName=store.table_name,
        Key=store.encode({"pk": RECOVERY_CONTROL_KEY}),
        UpdateExpression="SET paused = :paused",
        ExpressionAttributeValues=store.encode({":paused": paused}),
    )


def test_worker_logs_only_aggregate_read_and_model_observations(recovery, capsys):
    service, _, _, _ = recovery
    item = investigated(service)
    log = json.loads(capsys.readouterr().out)
    assert set(log) == {
        "event",
        "status",
        "model_attempted",
        "elapsed_ms",
        "dynamodb_read_requests",
        "dynamodb_consumed_read_units",
        "inputTokens",
        "outputTokens",
    }
    assert log["event"] == "investigation_usage"
    assert log["status"] == "awaiting_approval"
    assert log["model_attempted"] is True
    assert log["inputTokens"] == 10 and log["outputTokens"] == 20
    assert log["dynamodb_read_requests"] >= 3
    assert log["dynamodb_consumed_read_units"] > 0
    service.investigate(item.id)
    assert capsys.readouterr().out == ""


def test_manual_request_is_owned_and_recovers_a_committed_response(recovery):
    service, _, _, _ = recovery
    request = CloudIncidentCreate(description="Checkout failed after deployment")
    key = "unique-investigation-key"
    first = service.create_incident(request, "alice", idempotency_key=key)
    another_owner = service.create_incident(request, "bob", idempotency_key=key)
    assert another_owner.id != first.id
    set_recovery_pause(service.store, True)
    assert service.create_incident(request, "alice", idempotency_key=key).id == first.id
    with pytest.raises(DomainError) as mismatch:
        service.create_incident(
            CloudIncidentCreate(description="Different incident details"),
            "alice",
            idempotency_key=key,
        )
    assert mismatch.value.code == "idempotency_conflict"
    assert service.store.get("BUDGET#BUILD")["count"] == 2
    assert service.load(first.id)["origin"] == "manual"
    assert service.store.get(f"JOB#investigate#{first.id}")["incident_id"] == first.id
    with pytest.raises(DomainError) as rejected:
        service.create_incident(request, "alice", idempotency_key="short")
    assert rejected.value.code == "idempotency_key"


def test_concurrent_identical_investigations_create_one_job(recovery, monkeypatch):
    service, _, _, _ = recovery
    service.settings = service.settings.model_copy(update={"run_limit": 1})
    store = service.store
    original_get, original_transact = store.get, store.client.transact_write_items
    ready = Barrier(2, timeout=5)
    transaction_lock = Lock()

    def get_after_both_requests_miss(key):
        record = original_get(key)
        if key.startswith("REQUEST#") and record is None:
            ready.wait()
        return record

    def transact(**kwargs):
        # Serialize the calls into Moto, which shares an in-memory DynamoDB backend.
        with transaction_lock:
            return original_transact(**kwargs)

    monkeypatch.setattr(store, "get", get_after_both_requests_miss)
    monkeypatch.setattr(store.client, "transact_write_items", transact)
    request = CloudIncidentCreate(description="Checkout failed after deployment")
    with ThreadPoolExecutor(max_workers=2) as workers:
        futures = [
            workers.submit(
                service.create_incident, request, "alice", idempotency_key="same-retried-request"
            )
            for _ in range(2)
        ]
        first, second = [future.result(timeout=10) for future in futures]
    assert first.id == second.id
    assert store.get("BUDGET#BUILD")["count"] == 1
    assert [row["id"] for row in store.for_owner("alice")] == [first.id]


def test_unavailable_provider_serves_recorded_incident_and_blocks_decision(recovery):
    service, target, clock, _ = recovery
    item = investigated(service)
    target.alias.side_effect = BotoCoreError()
    target.snapshot.side_effect = BotoCoreError()
    visible = service.get_incident(item.id, item.owner)
    assert visible.status == "awaiting_approval"
    assert visible.approval_gate == "provider_unavailable"
    assert visible.proposal == item.proposal and visible.evidence == item.evidence
    assert service.load(item.id)["status"] == "awaiting_approval"
    with pytest.raises(DomainError) as unavailable:
        approve(service, item)
    assert unavailable.value.status == 503
    assert unavailable.value.code == "deployment_unavailable"
    assert service.store.get(f"JOB#execute#{item.id}") is None
    assert service.store.get(f"DECISION#{item.proposal.id}") is None
    clock[0] += 301
    assert service.get_incident(item.id, item.owner).status == "expired"
    target.rollback.assert_not_called()


def test_owner_pause_keeps_history_and_stops_new_approvals_and_investigations(recovery):
    service, target, _, _ = recovery
    item = investigated(service)
    request = CloudIncidentCreate(description="Another failing deployment")
    queued = service.create_incident(request, item.owner)
    set_recovery_pause(service.store, True)
    assert service.get_incident(item.id, item.owner).approval_gate == "paused"
    with pytest.raises(DomainError) as admission:
        service.create_incident(request, item.owner)
    assert admission.value.code == "recovery_paused"
    with pytest.raises(DomainError) as decision:
        approve(service, item)
    assert decision.value.code == "recovery_paused"
    assert service.store.get(f"DECISION#{item.proposal.id}") is None
    assert service.store.get("BUDGET#BUILD")["count"] == 2
    service.investigate(queued.id)
    assert service.load(queued.id)["status"] == "blocked"
    service.investigator.recommend.assert_called_once()
    set_recovery_pause(service.store, False)
    assert service.get_incident(item.id, item.owner).approval_gate is None
    assert approve(service, item).status == "executing"
    service.execute(item.id)
    assert service.get_incident(item.id, item.owner).status == "verified"
    target.rollback.assert_called_once()


def test_pause_between_execution_claim_and_dispatch_stops_the_write(recovery):
    service, target, _, _ = recovery
    item = investigated(service)
    approve(service, item)
    dispatch = Mock()

    def rollback(_proposal, *, before_dispatch):
        set_recovery_pause(service.store, True)
        before_dispatch()
        dispatch()

    target.rollback.side_effect = rollback
    service.execute(item.id)
    dispatch.assert_not_called()
    assert service.get_incident(item.id, item.owner).status == "blocked"
    assert service.store.get("LOCK#checkout-dev") is None
    assert service.store.get(f"CLAIM#{item.proposal.id}")["incident_id"] == item.id
    set_recovery_pause(service.store, False)
    service.execute(item.id)
    dispatch.assert_not_called()


def test_approval_executes_once_and_verifies_aws_checks(recovery):
    service, target, _, _ = recovery
    incident = investigated(service)
    assert incident.status == "awaiting_approval"
    target.rollback.assert_not_called()
    approve(service, incident)
    decision_key = f"DECISION#{incident.proposal.id}"
    recorded_decision = service.store.get(decision_key)
    service.execute(incident.id)
    service.execute(incident.id)
    assert service.get_incident(incident.id, incident.owner).status == "verified"
    assert target.rollback.call_count == 1
    assert service.store.get(decision_key) == recorded_decision
    assert service.store.get(f"CLAIM#{incident.proposal.id}")["owner"] == incident.owner


def test_wrong_owner_never_reads_or_decides_an_incident(recovery):
    service, target, _, _ = recovery
    item = investigated(service)
    for operation in [
        lambda: service.get_incident(item.id, "bob"),
        lambda: service.decide(
            item.id,
            "bob",
            DecisionCreate(decision="approve", action_hash=item.proposal.action_hash),
            "unique-decision-key",
        ),
    ]:
        with pytest.raises(DomainError) as error:
            operation()
        assert error.value.status == 404
    target.rollback.assert_not_called()


def test_stale_revision_and_forged_hash_cannot_create_execution_job(recovery):
    service, target, _, deployment = recovery
    item = investigated(service)
    with pytest.raises(DomainError):
        service.decide(
            item.id,
            item.owner,
            DecisionCreate(decision="approve", action_hash="0" * 64),
            "unique-decision-key",
        )
    deployment.revision = "a-new-deployment"
    with pytest.raises(DomainError):
        approve(service, item)
    assert service.store.get(f"JOB#execute#{item.id}") is None
    target.rollback.assert_not_called()


@pytest.mark.parametrize("phase", ["decision", "execution"])
def test_production_alias_is_rejected_even_with_consistent_action_hashes(recovery, phase):
    service, target, _, _ = recovery
    incident = investigated(service)
    if phase == "execution":
        approve(service, incident)
    record = service.load(incident.id, incident.owner)
    record["proposal"]["alias"] = "prod"
    record["proposal"]["action_hash"] = proposal_hash(Proposal.model_validate(record["proposal"]))
    service.save(record)
    if phase == "execution":
        key = f"DECISION#{incident.proposal.id}"
        decision = service.store.get(key)
        decision["action_hash"] = record["proposal"]["action_hash"]
        service.store.transact([service.store.put_op(key, decision, decision["version"])])
        service.execute(incident.id)
        assert service.get_incident(incident.id, incident.owner).status == "blocked"
    else:
        changed = service.get_incident(incident.id, incident.owner)
        with pytest.raises(DomainError) as error:
            approve(service, changed)
        assert error.value.code == "stale_deployment"
        assert service.store.get(f"JOB#execute#{incident.id}") is None
    target.rollback.assert_not_called()


def completed_write_with_stale_health(recovery):
    service, target, clock, _ = recovery
    incident = investigated(service)
    approve(service, incident)
    settled_checks = target.checks.side_effect
    target.checks.side_effect = lambda qualifier: (
        settled_checks(qualifier)
        if qualifier == "1"
        else [
            {"name": name, "passed": False, "version": "2"}
            for name in ("checkout", "pricing", "contract")
        ]
    )
    service.execute(incident.id)
    assert service.load(incident.id)["status"] == "needs_review"
    assert target.rollback.call_count == 1
    target.rollback.reset_mock()
    target.checks.reset_mock()
    target.checks.side_effect = settled_checks
    return service, target, clock, incident


def test_authenticated_read_reconciles_settled_write_without_reusing_approval(recovery):
    service, target, clock, incident = completed_write_with_stale_health(recovery)
    clock[0] += 600  # Approval expiry prevents dispatch, not read-only outcome checks.
    result = service.get_incident(incident.id, incident.owner)
    assert result.status == "verified"
    assert result.execution.verified and result.execution.checks_passed == 3
    assert service.load(incident.id)["initial_execution"]["checks_passed"] == 0
    assert service.store.get(f"CLAIM#{incident.proposal.id}")["incident_id"] == incident.id
    target.rollback.assert_not_called()
    target.checks.assert_called_once_with("dev")
    count = len(result.events)
    assert len(service.get_incident(incident.id, incident.owner).events) == count
    assert target.checks.call_count == 1
    service.investigator.recommend.assert_called_once()


def test_legacy_consumed_decision_still_reconciles_without_a_claim(recovery):
    service, target, _, incident = completed_write_with_stale_health(recovery)
    store = service.store
    key = f"DECISION#{incident.proposal.id}"
    decision = store.get(key)
    store.replace(key, decision | {"consumed": True}, decision["version"])
    store.client.delete_item(
        TableName=store.table_name, Key=store.encode({"pk": f"CLAIM#{incident.proposal.id}"})
    )
    assert service.get_incident(incident.id, incident.owner).status == "verified"
    service.execute(incident.id)
    target.rollback.assert_not_called()


def test_queue_delivery_cannot_reuse_legacy_consumed_decision(recovery):
    service, target, _, _ = recovery
    incident = investigated(service)
    approve(service, incident)
    key = f"DECISION#{incident.proposal.id}"
    decision = service.store.get(key)
    service.store.replace(key, decision | {"consumed": True}, decision["version"])
    service.execute(incident.id)
    assert service.store.get(f"CLAIM#{incident.proposal.id}") is None
    target.rollback.assert_not_called()


def test_claim_requires_the_approval_version_seen_by_the_executor(recovery, monkeypatch):
    service, target, _, _ = recovery
    incident = investigated(service)
    approve(service, incident)
    store = service.store
    key = f"DECISION#{incident.proposal.id}"
    original = store.client.transact_write_items

    def advance_decision_version(**kwargs):
        decision = store.get(key)
        original(TransactItems=[store.put_op(key, decision, decision["version"])])
        return original(**kwargs)

    monkeypatch.setattr(store.client, "transact_write_items", advance_decision_version)
    service.execute(incident.id)
    assert store.get(f"CLAIM#{incident.proposal.id}") is None
    assert service.load(incident.id)["execution_phase"] == "queued"
    target.rollback.assert_not_called()


def test_reconciliation_requires_claim_bound_to_the_recorded_incident(recovery):
    service, target, _, incident = completed_write_with_stale_health(recovery)
    store = service.store
    key = f"CLAIM#{incident.proposal.id}"
    claim = store.get(key)
    store.replace(key, claim | {"incident_id": "another-incident"}, claim["version"])
    assert service.get_incident(incident.id, incident.owner).status == "needs_review"
    target.checks.assert_not_called()
    target.rollback.assert_not_called()


@pytest.mark.parametrize("change", ["owner", "hash", "consumed", "decision", "incident_id"])
def test_reconciliation_rejects_unbound_or_unconsumed_decisions(recovery, change):
    service, target, _, incident = completed_write_with_stale_health(recovery)
    key = f"DECISION#{incident.proposal.id}"
    decision = service.store.get(key)
    field, value = {
        "owner": ("owner", "bob"),
        "hash": ("action_hash", "0" * 64),
        "consumed": ("consumed", False),
        "decision": ("decision", "reject"),
        "incident_id": ("incident_id", "another-incident"),
    }[change]
    decision[field] = value
    service.store.transact([service.store.put_op(key, decision, decision["version"])])
    assert service.get_incident(incident.id, incident.owner).status == "needs_review"
    target.checks.assert_not_called()
    target.rollback.assert_not_called()


@pytest.mark.parametrize(
    "field,value",
    [
        ("alias", "prod"),
        ("function_name", "checkout-prod"),
        ("region", "eu-west-1"),
        ("evidence_ids", ["deployment", "errors"]),
    ],
)
def test_reconciliation_rejects_changed_scope_even_with_matching_hashes(recovery, field, value):
    service, target, _, incident = completed_write_with_stale_health(recovery)
    record = service.load(incident.id, incident.owner)
    record["proposal"][field] = value
    record["proposal"]["action_hash"] = proposal_hash(Proposal.model_validate(record["proposal"]))
    service.save(record)
    key = f"DECISION#{incident.proposal.id}"
    decision = service.store.get(key)
    decision["action_hash"] = record["proposal"]["action_hash"]
    service.store.transact([service.store.put_op(key, decision, decision["version"])])
    assert service.get_incident(incident.id, incident.owner).status == "needs_review"
    target.checks.assert_not_called()
    target.rollback.assert_not_called()


def test_reconciliation_never_exposes_another_owners_incident(recovery):
    service, target, _, incident = completed_write_with_stale_health(recovery)
    with pytest.raises(DomainError) as error:
        service.get_incident(incident.id, "bob")
    assert error.value.status == 404
    target.checks.assert_not_called()
    target.rollback.assert_not_called()


@pytest.mark.parametrize(
    "failure", ["stale_version", "business_failure", "revision_change", "outage"]
)
def test_reconciliation_requires_three_fresh_checks_and_stable_revision(recovery, failure):
    from botocore.exceptions import BotoCoreError

    service, target, _, incident = completed_write_with_stale_health(recovery)
    if failure == "outage":
        target.checks.side_effect = BotoCoreError()
    elif failure == "revision_change":
        target.alias.side_effect = [
            {"FunctionVersion": "1", "RevisionId": "revision-3"},
            {"FunctionVersion": "1", "RevisionId": "revision-4"},
        ]
    else:
        target.checks.side_effect = None
        target.checks.return_value = [
            {
                "name": name,
                "passed": failure != "business_failure",
                "version": "2" if failure == "stale_version" else "1",
            }
            for name in ("checkout", "pricing", "contract")
        ]
    assert service.get_incident(incident.id, incident.owner).status == "needs_review"
    target.rollback.assert_not_called()


def test_expired_approval_cannot_execute_and_lock_is_released(recovery):
    service, target, clock, _ = recovery
    item = investigated(service)
    approve(service, item)
    clock[0] += 301
    service.execute(item.id)
    assert service.get_incident(item.id, item.owner).status == "expired"
    target.rollback.assert_not_called()
    assert "Item" not in service.store.client.get_item(
        TableName=service.store.table_name, Key=service.store.encode({"pk": "LOCK#checkout-dev"})
    )


@pytest.mark.parametrize("observer", ["read", "delivery", "next approval"])
def test_delayed_undispatched_job_releases_lock(recovery, observer):
    service, target, clock, _ = recovery
    first = investigated(service)
    approve(service, first)
    clock[0] += 151
    second = investigated(service, owner="bob")

    if observer == "read":
        assert service.get_incident(first.id, first.owner).status == "needs_review"
        assert service.store.get("LOCK#checkout-dev") is None
    elif observer == "delivery":
        service.execute(first.id)
        assert service.store.get("LOCK#checkout-dev") is None

    assert approve(service, second).status == "executing"
    service.execute(first.id)
    assert approve(service, first).status == "needs_review"
    assert service.store.get(f"DECISION#{first.proposal.id}")["consumed"] is False
    assert service.store.get("LOCK#checkout-dev")["incident_id"] == second.id
    events = service.get_incident(first.id, first.owner).events
    assert sum(event.title == "Execution closed before dispatch" for event in events) == 1
    target.rollback.assert_not_called()


class WorkerInterrupted(BaseException):
    pass


def test_interrupted_claim_releases_lock_after_the_workers_lease(recovery):
    service, target, clock, _ = recovery
    first = investigated(service)
    approve(service, first)
    assert service.store.get("LOCK#checkout-dev")["lease_until"] == 1150
    clock[0] += 100
    target.checks.side_effect = WorkerInterrupted
    with pytest.raises(WorkerInterrupted):
        service.execute(first.id)

    assert service.store.get("LOCK#checkout-dev")["lease_until"] == 1250
    clock[0] += 51
    assert service.get_incident(first.id, first.owner).status == "executing"
    assert service.store.get("LOCK#checkout-dev")["incident_id"] == first.id
    clock[0] += 100
    service.execute(first.id)
    assert service.get_incident(first.id, first.owner).status == "needs_review"
    assert service.store.get("LOCK#checkout-dev") is None
    assert service.store.get(f"CLAIM#{first.proposal.id}")["incident_id"] == first.id
    target.rollback.assert_not_called()


def test_new_approval_can_close_legacy_review_without_a_receipt(recovery):
    service, target, clock, _ = recovery
    first = investigated(service)
    approve(service, first)
    previous = service.load(first.id)
    previous.pop("execution_phase")
    previous["status"] = "needs_review"
    service.save(previous)
    clock[0] += 151

    second = investigated(service)
    assert approve(service, second).status == "executing"
    assert service.load(first.id)["execution_phase"] == "cancelled"
    assert service.store.get("LOCK#checkout-dev")["incident_id"] == second.id
    target.rollback.assert_not_called()


def test_stale_worker_is_fenced_when_dispatch_and_cleanup_race(recovery, monkeypatch):
    service, target, clock, _ = recovery
    first = investigated(service)
    second = investigated(service)
    approve(service, first)
    replace = service.store.replace
    provider_write = Mock()

    def replace_after_cleanup(key, value, expected, **kwargs):
        if value.get("execution_phase") == "dispatch_started":
            clock[0] += 151
            assert approve(service, second).status == "executing"
        return replace(key, value, expected, **kwargs)

    def rollback(proposal, *, before_dispatch):
        before_dispatch()
        provider_write()

    monkeypatch.setattr(service.store, "replace", replace_after_cleanup)
    target.rollback.side_effect = rollback
    service.execute(first.id)
    provider_write.assert_not_called()
    assert service.store.get("LOCK#checkout-dev")["incident_id"] == second.id
    assert service.get_incident(first.id, first.owner).status == "needs_review"


def test_worker_interrupted_after_receipt_stays_locked(recovery):
    service, target, clock, _ = recovery
    first = investigated(service)
    approve(service, first)

    def rollback(proposal, *, before_dispatch):
        before_dispatch()
        raise WorkerInterrupted

    target.rollback.side_effect = rollback
    with pytest.raises(WorkerInterrupted):
        service.execute(first.id)
    clock[0] += 301

    second = investigated(service)
    with pytest.raises(DomainError):
        approve(service, second)
    service.execute(first.id)
    assert target.rollback.call_count == 1
    assert service.get_incident(first.id, first.owner).status == "needs_review"
    assert service.store.get("LOCK#checkout-dev")["incident_id"] == first.id


def test_duplicate_decision_is_idempotent_and_second_key_is_rejected(recovery):
    service, _, _, _ = recovery
    item = investigated(service)
    approve(service, item)
    assert approve(service, item).status == "executing"
    with pytest.raises(DomainError) as error:
        service.decide(
            item.id,
            item.owner,
            DecisionCreate(decision="approve", action_hash=item.proposal.action_hash),
            "a-different-decision-key",
        )
    assert error.value.code == "approval_used"


def test_ambiguous_alias_write_is_never_retried_and_retains_target_lock(recovery):
    service, target, _, _ = recovery
    item = investigated(service)
    approve(service, item)

    def timeout(proposal, *, before_dispatch):
        before_dispatch()
        raise TimeoutError("response lost")

    target.rollback.side_effect = timeout
    service.execute(item.id)
    service.execute(item.id)
    assert target.rollback.call_count == 1
    assert service.get_incident(item.id, item.owner).status == "needs_review"
    assert "Item" in service.store.client.get_item(
        TableName=service.store.table_name, Key=service.store.encode({"pk": "LOCK#checkout-dev"})
    )
    second = investigated(service)
    with pytest.raises(DomainError):
        approve(service, second)


def test_revision_is_checked_again_after_approval(recovery):
    service, target, _, deployment = recovery
    item = investigated(service)
    approve(service, item)
    deployment.revision = "changed-after-approval"
    service.execute(item.id)
    assert service.get_incident(item.id, item.owner).status == "blocked"
    target.rollback.assert_not_called()


def test_forged_queue_message_without_approval_does_nothing(recovery):
    service, target, _, _ = recovery
    item = investigated(service)
    service.execute(item.id)
    target.rollback.assert_not_called()


def test_duplicate_investigation_does_not_repeat_model_usage(recovery):
    service, _, _, _ = recovery
    item = investigated(service)
    service.investigate(item.id)
    assert service.investigator.recommend.call_count == 1


def test_guardrails_outage_and_injected_tool_results_fail_closed(recovery):
    service, target, _, _ = recovery
    service.guardrails.check.side_effect = DomainError(
        503, "screening_unavailable", "Screening unavailable"
    )
    item = investigated(service)
    assert item.status == "failed"
    service.investigator.recommend.assert_not_called()
    target.rollback.assert_not_called()


def test_request_policy_screens_only_the_user_request_before_evidence_or_model(recovery):
    service, target, _, _ = recovery
    item = investigated(service)
    assert item.status == "awaiting_approval"
    service.request_guardrails.check.assert_called_once_with("Checkout fails after deployment")
    screened = [call.args[0] for call in service.guardrails.check.call_args_list]
    assert screened[:3] == ["bounded evidence"] * 3
    assert len(screened) == 4  # Evidence and final recommendation remain screened.
    target.rollback.assert_not_called()


@pytest.mark.parametrize(
    "code,status", [("content_blocked", "blocked"), ("screening_unavailable", "failed")]
)
def test_request_policy_denial_or_outage_stops_before_evidence_and_model(recovery, code, status):
    service, target, _, _ = recovery
    service.request_guardrails.check.side_effect = DomainError(422, code, "Request policy stopped")
    item = investigated(service)
    assert item.status == status
    target.snapshot.assert_not_called()
    service.investigator.recommend.assert_not_called()
    target.rollback.assert_not_called()


@pytest.mark.parametrize("action", ["no_action", "manual_review"])
def test_non_recovery_recommendations_have_no_approval(action, recovery):
    service, target, _, _ = recovery
    service.investigator.recommend.return_value = Recommendation(
        action=action, summary="Review evidence", evidence_ids=[]
    )
    item = investigated(service)
    assert item.proposal is None
    assert item.status == ("no_action" if action == "no_action" else "needs_review")
    target.rollback.assert_not_called()


def test_owner_filter_precedes_history_limit_and_stats_count_all(recovery):
    service, _, _, _ = recovery
    for i in range(105):
        service.store.put_new(
            f"INC#a{i}",
            {
                "id": f"a{i}",
                "owner": "alice",
                "description": "A recorded incident",
                "scenario": "regression",
                "status": "no_action",
                "created_at": f"2026-11-22T{i:03}",
                "updated_at": "2026-11-22",
            },
        )
    assert len(service.list_incidents("alice")) == 100
    assert service.stats("alice")["investigations"] == 105
    assert service.list_incidents("bob") == []


def test_approval_already_expired_at_submission_is_rejected(recovery):
    service, target, clock, _ = recovery
    item = investigated(service)
    clock[0] += 301
    with pytest.raises(DomainError) as error:
        approve(service, item)
    assert error.value.status == 410
    target.rollback.assert_not_called()


def test_approval_expiring_during_control_checks_cannot_dispatch_an_alias_write(recovery):
    service, target, clock, _ = recovery
    item = investigated(service)
    approve(service, item)

    def delayed_checks(_qualifier):
        clock[0] = item.proposal.expires_at + 1
        return [
            {"name": name, "passed": True, "version": "1"}
            for name in ("checkout", "pricing", "contract")
        ]

    target.checks.side_effect = delayed_checks
    service.execute(item.id)
    assert service.get_incident(item.id, item.owner).status == "expired"
    target.rollback.assert_not_called()


def test_uncertain_completed_write_is_reconciled_without_dispatching_again(recovery):
    service, target, clock, deployment = recovery
    item = investigated(service)
    approve(service, item)

    def committed_but_response_lost(proposal, *, before_dispatch):
        before_dispatch()
        deployment.current_version = proposal.target_version
        deployment.revision = "revision-after-unknown-write"
        deployment.health = "healthy"
        raise TimeoutError("AWS response was not received")

    target.rollback.side_effect = committed_but_response_lost
    service.execute(item.id)
    assert service.load(item.id)["status"] == "needs_review"
    clock[0] = item.proposal.expires_at + 600
    assert service.get_incident(item.id, item.owner).status == "verified"
    service.execute(item.id)
    assert target.rollback.call_count == 1
    record = service.load(item.id)
    assert record["initial_execution"]["checks_passed"] == 0
    assert "uncertain" in record["initial_execution"]["message"]


@pytest.mark.parametrize("checks", [[], [{"name": "checkout", "passed": True, "version": "1"}]])
def test_incomplete_control_checks_never_create_approval(recovery, checks):
    service, target, _, _ = recovery
    target.checks.side_effect = None
    target.checks.return_value = checks
    item = investigated(service)
    assert item.status == "failed"
    assert item.proposal is None
    target.rollback.assert_not_called()


def test_verification_exception_after_write_keeps_the_target_locked(recovery):
    service, target, _, _ = recovery
    item = investigated(service)
    approve(service, item)
    original = target.rollback.side_effect

    def update_then_lose_verification(proposal, *, before_dispatch):
        response = original(proposal, before_dispatch=before_dispatch)
        target.alias.side_effect = TimeoutError("Verification response lost")
        return response

    target.rollback.side_effect = update_then_lose_verification
    service.execute(item.id)
    assert service.load(item.id)["status"] == "needs_review"
    assert "Item" in service.store.client.get_item(
        TableName=service.store.table_name, Key=service.store.encode({"pk": "LOCK#checkout-dev"})
    )
    service.execute(item.id)
    assert target.rollback.call_count == 1


@pytest.mark.parametrize(
    "code,status",
    [("PreconditionFailedException", "blocked"), ("ServiceException", "needs_review")],
)
def test_aws_rejection_and_uncertain_error_are_not_retried(code, status, recovery):
    from botocore.exceptions import ClientError

    service, target, _, _ = recovery
    item = investigated(service)
    approve(service, item)

    def reject(proposal, *, before_dispatch):
        before_dispatch()
        raise ClientError({"Error": {"Code": code, "Message": "test"}}, "UpdateAlias")

    target.rollback.side_effect = reject
    service.execute(item.id)
    assert service.load(item.id)["status"] == status
    service.execute(item.id)
    assert target.rollback.call_count == 1


@pytest.mark.parametrize("followup", ["GetAlias", "DescribeServices"])
def test_denied_read_after_write_retains_receipt_and_reconciles_once(recovery, followup):
    from botocore.exceptions import ClientError

    service, target, _, deployment = recovery
    item = investigated(service)
    approve(service, item)
    alias = target.alias.side_effect
    denied = ClientError({"Error": {"Code": "AccessDeniedException"}}, followup)

    def update(proposal, *, before_dispatch):
        before_dispatch()
        assert service.load(item.id)["execution"]["verified"] is False
        deployment.current_version = proposal.target_version
        deployment.revision = "updated"
        target.alias.side_effect = denied
        if followup == "DescribeServices":
            raise denied  # The adapter's own follow-up read, before rollback() returns.
        return {"FunctionVersion": proposal.target_version, "RevisionId": "updated"}

    target.rollback.side_effect = update
    service.execute(item.id)
    stored = service.get_incident(item.id, item.owner)
    assert stored.status == "needs_review" and stored.execution.to_version == "1"
    assert service.store.get("LOCK#checkout-dev")["incident_id"] == item.id
    target.alias.side_effect = alias
    assert service.get_incident(item.id, item.owner).status == "verified"
    service.execute(item.id)
    assert target.rollback.call_count == 1
    assert not service.store.get("LOCK#checkout-dev")


@pytest.mark.parametrize("when", ["initial", "recheck"])
def test_unmeasured_deployment_requires_review(recovery, when):
    service, target, _, deployment = recovery
    unknown = deployment.model_copy(update={"health": "unknown"})
    target.snapshot.side_effect = [unknown] if when == "initial" else [deployment, unknown]
    item = investigated(service)
    assert item.status == "needs_review" and item.proposal is None
    if when == "initial":
        service.investigator.recommend.assert_not_called()
    target.rollback.assert_not_called()


def test_provider_preflight_rejection_leaves_no_receipt_or_lock(recovery):
    service, target, _, _ = recovery
    item = investigated(service)
    approve(service, item)
    target.rollback.side_effect = DomainError(409, "stale_deployment", "Deployment changed.")
    service.execute(item.id)
    record = service.load(item.id)
    assert record["status"] == "blocked" and not record.get("execution")
    assert not service.store.get("LOCK#checkout-dev")


def test_incomplete_website_dispatch_keeps_manual_review_even_if_probes_settle(recovery):
    from botocore.exceptions import ClientError

    service, target, _, deployment = recovery
    from types import SimpleNamespace

    config = SimpleNamespace(
        **(service.settings.model_dump() | {"project_key": "website", "project_revision": 2})
    )
    target.project.connection.kind = "cloudfront"
    target.project.health_checks = [SimpleNamespace(name=name) for name in service.check_names]
    target.control_checks.return_value = target.checks("1")
    service = CloudRecoveryService(
        config,
        service.store,
        target,
        service.guardrails,
        service.investigator,
        service.clock,
        request_guardrails=service.request_guardrails,
    )
    item = investigated(service)
    approve(service, item)

    def partial(proposal, *, before_dispatch):
        before_dispatch()
        deployment.current_version = proposal.target_version
        deployment.revision = "new"
        raise ClientError({"Error": {"Code": "AccessDenied"}}, "CreateInvalidation")

    target.rollback.side_effect = partial
    service.execute(item.id)
    assert service.get_incident(item.id, item.owner).status == "needs_review"
    assert service.load(item.id)["cache_invalidation_pending"]
    assert service.store.get("LOCK#checkout-dev")["incident_id"] == item.id
    service.execute(item.id)
    assert target.rollback.call_count == 1


def test_gateway_event_routes_preserve_cloud_workflow_and_ownership(recovery, monkeypatch):
    import json
    import time
    from types import SimpleNamespace

    from mangum import Mangum
    from revertguard.cloud.api import create_cloud_app

    service, target, _, _ = recovery
    handler = Mangum(create_cloud_app(service.settings, service=service), lifespan="off")

    def call(method, path, body=None, owner="alice", extra_headers=None):
        event = {
            "version": "2.0",
            "routeKey": "ANY /api/{proxy+}",
            "rawPath": path,
            "rawQueryString": "",
            "headers": {
                "host": "api.test",
                "content-type": "application/json",
                **(extra_headers or {}),
            },
            "requestContext": {
                "stage": "$default",
                "requestId": "test-request",
                "http": {"method": method, "path": path, "sourceIp": "127.0.0.1"},
                "authorizer": {
                    "jwt": {
                        "claims": {
                            "sub": owner,
                            "iss": service.settings.issuer,
                            "client_id": service.settings.client_id,
                            "token_use": "access",
                            "exp": time.time() + 3600,
                            "cognito:groups": "operators",
                        }
                    }
                },
            },
            "body": json.dumps(body) if body is not None else None,
            "isBase64Encoded": False,
        }
        response = handler(event, SimpleNamespace(aws_request_id="test"))
        return response["statusCode"], json.loads(response["body"])

    assert call("GET", "/api/session")[1]["mode"] == "cloud"
    monkeypatch.setenv("REVERTGUARD_RELEASE_REVISION", "invalid-revision")
    assert call("GET", "/api/health")[1]["release_revision"] == "unverified"
    monkeypatch.setenv("REVERTGUARD_RELEASE_REVISION", "ab" * 20)
    assert call("GET", "/api/health")[1]["release_revision"] == "ab" * 20
    assert call("GET", "/api/targets")[0] == 200
    assert (
        call("POST", "/api/incidents", {"description": "A new error", "scenario": "healthy"})[0]
        == 422
    )
    body = {"description": "Checkout failed after deployment"}
    headers = {"idempotency-key": "unique-investigation-key"}
    status, item = call("POST", "/api/incidents", body, extra_headers=headers)
    assert status == 202
    assert call("POST", "/api/incidents", body, extra_headers=headers) == (202, item)
    service.investigate(item["id"])
    assert call("GET", f"/api/incidents/{item['id']}", owner="bob")[0] == 404
    assert call("GET", "/api/incidents")[1][0]["id"] == item["id"]
    assert call("GET", "/api/stats")[1]["investigations"] == 1
    assert call("GET", f"/api/incidents/{item['id']}/events")[1]
    item = call("GET", f"/api/incidents/{item['id']}")[1]
    status, _ = call(
        "POST",
        f"/api/incidents/{item['id']}/decision",
        {"decision": "approve", "action_hash": item["proposal"]["action_hash"]},
        extra_headers={"idempotency-key": "unique-decision-key"},
    )
    assert status == 200
    service.execute(item["id"])
    assert call("GET", f"/api/incidents/{item['id']}")[1]["status"] == "verified"
    assert target.rollback.call_count == 1
