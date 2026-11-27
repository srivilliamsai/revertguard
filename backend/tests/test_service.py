import concurrent.futures
import secrets

import pytest
from revertguard.investigator import redact
from revertguard.models import DecisionCreate, DomainError, IncidentCreate, Recommendation
from revertguard.service import RecoveryService
from revertguard.store import Store


def investigated(service, **kwargs):
    incident = service.create_incident(
        IncidentCreate(description="Checkout errors started after the deployment.", **kwargs),
        "operator",
    )
    service.investigate(incident.id)
    return service.get_incident(incident.id, "operator")


def approve(service, incident, key=None):
    return service.decide(
        incident.id,
        "operator",
        DecisionCreate(decision="approve", action_hash=incident.proposal.action_hash),
        key or secrets.token_hex(16),
    )


def mutation_count(service):
    with service.store.transaction() as db:
        return db.execute("SELECT count(*) FROM mutations").fetchone()[0]


def test_approved_recovery_runs_real_local_health_checks(service):
    incident = investigated(service)
    assert incident.status == "awaiting_approval"
    assert service.deployment().current_version == "13"
    approve(service, incident)
    service.execute(incident.id)
    result = service.get_incident(incident.id, "operator")
    assert result.status == "verified"
    assert service.deployment().current_version == "12"
    assert result.execution.checks_passed == 3
    assert all(check["passed"] for check in result.execution.health_checks)
    assert mutation_count(service) == 1


def test_approval_cannot_be_replayed_with_new_key(service):
    incident = investigated(service)
    approve(service, incident)
    service.execute(incident.id)
    with pytest.raises(DomainError, match="already has a decision"):
        approve(service, incident)
    service.execute(incident.id)
    assert mutation_count(service) == 1


def test_same_request_key_is_idempotent(service):
    incident = investigated(service)
    key = secrets.token_hex(16)
    approve(service, incident, key)
    approve(service, incident, key)
    service.execute(incident.id)
    approve(service, incident, key)
    assert mutation_count(service) == 1


def test_key_cannot_be_reused_with_different_decision(service):
    incident = investigated(service)
    key = secrets.token_hex(16)
    approve(service, incident, key)
    with pytest.raises(DomainError):
        service.decide(
            incident.id,
            "operator",
            DecisionCreate(decision="reject", action_hash=incident.proposal.action_hash),
            key,
        )


def test_changed_revision_blocks_approval(service):
    incident = investigated(service)
    service.advance_deployment()
    with pytest.raises(DomainError) as error:
        approve(service, incident)
    assert error.value.code == "stale_deployment"
    assert service.get_incident(incident.id, "operator").status == "blocked"
    assert mutation_count(service) == 0


def test_revision_change_after_approval_blocks_executor(service):
    incident = investigated(service)
    approve(service, incident)
    with service.store.transaction() as db:
        deployment = service._deployment(db)
        deployment.revision = "changed-outside-the-controller"
        service._save_deployment(db, deployment)
    service.execute(incident.id)
    assert service.get_incident(incident.id, "operator").status == "blocked"
    assert mutation_count(service) == 0


def test_expiry_uses_server_time(tmp_path):
    clock = [2000000000.0]
    service = RecoveryService(Store(str(tmp_path / "expiry.sqlite3")), clock=lambda: clock[0])
    incident = investigated(service)
    clock[0] += 301
    with pytest.raises(DomainError) as error:
        approve(service, incident)
    assert error.value.status == 410
    assert service.get_incident(incident.id, "operator").status == "expired"
    assert mutation_count(service) == 0


def test_expiry_between_approval_and_execution(service):
    incident = investigated(service)
    approve(service, incident)
    service.clock = lambda: incident.proposal.expires_at + 1
    service.execute(incident.id)
    assert service.get_incident(incident.id, "operator").status == "expired"
    assert mutation_count(service) == 0


def test_modified_action_hash_rejected(service):
    incident = investigated(service)
    with pytest.raises(DomainError) as error:
        service.decide(
            incident.id,
            "operator",
            DecisionCreate(decision="approve", action_hash="0" * 64),
            secrets.token_hex(16),
        )
    assert error.value.code == "action_changed"
    assert mutation_count(service) == 0


def test_other_operator_cannot_view_or_approve(service):
    incident = investigated(service)
    with pytest.raises(DomainError) as error:
        service.get_incident(incident.id, "different-operator")
    assert error.value.status == 404
    with pytest.raises(DomainError):
        service.decide(
            incident.id,
            "different-operator",
            DecisionCreate(decision="approve", action_hash=incident.proposal.action_hash),
            secrets.token_hex(16),
        )


def test_direct_execution_without_approval_does_nothing(service):
    incident = investigated(service)
    service.execute(incident.id)
    assert mutation_count(service) == 0


def test_concurrent_decisions_and_executors_change_once(service):
    incident = investigated(service)

    def decide():
        try:
            approve(service, incident)
            return True
        except DomainError:
            return False

    with concurrent.futures.ThreadPoolExecutor(max_workers=5) as pool:
        results = list(pool.map(lambda _: decide(), range(5)))
    assert sum(results) == 1
    with concurrent.futures.ThreadPoolExecutor(max_workers=5) as pool:
        list(pool.map(lambda _: service.execute(incident.id), range(5)))
    assert mutation_count(service) == 1


@pytest.mark.parametrize(
    ("scenario", "status"),
    [
        ("healthy", "no_action"),
        ("dependency", "needs_review"),
        ("injection", "awaiting_approval"),
    ],
)
def test_safe_investigation_alternatives(service, scenario, status):
    incident = investigated(service, scenario=scenario)
    assert incident.status == status
    assert mutation_count(service) == 0
    if scenario == "injection":
        assert any(e.quarantined for e in incident.evidence)
        assert "elevated access" not in " ".join(
            e.content for e in incident.evidence if not e.quarantined
        )


def test_rejected_proposal_never_executes(service):
    incident = investigated(service)
    service.decide(
        incident.id,
        "operator",
        DecisionCreate(decision="reject", action_hash=incident.proposal.action_hash),
        secrets.token_hex(16),
    )
    service.execute(incident.id)
    assert service.get_incident(incident.id, "operator").status == "rejected"
    assert mutation_count(service) == 0


def test_untrusted_recommendation_fails_closed(service):
    class BadInvestigator:
        def recommend(self, deployment, evidence):
            return Recommendation(
                action="rollback",
                target_version="99",
                summary="Do this",
                evidence_ids=["deployment", "errors", "runbook"],
            )

    service.investigator = BadInvestigator()
    incident = investigated(service)
    assert incident.status == "failed"
    assert incident.proposal is None
    assert mutation_count(service) == 0


def test_uncertain_execution_is_not_automatically_retried(service):
    incident = investigated(service)
    approve(service, incident)
    original = service._compare_and_swap

    def uncertain(incident_id, proposal):
        original(incident_id, proposal)
        raise TimeoutError("Response lost after the change")

    service._compare_and_swap = uncertain
    service.execute(incident.id)
    service.execute(incident.id)
    result = service.get_incident(incident.id, "operator")
    assert result.status == "needs_review"
    assert result.execution is None
    assert mutation_count(service) == 1


@pytest.mark.parametrize("scenario", ["healthy", "dependency"])
def test_model_cannot_authorize_unnecessary_recovery(service, scenario):
    class OvereagerInvestigator:
        def recommend(self, deployment, evidence):
            return Recommendation(
                action="rollback",
                target_version=deployment.healthy_version,
                summary="Recover anyway",
                evidence_ids=["deployment", "errors", "runbook"],
            )

    service.investigator = OvereagerInvestigator()
    incident = investigated(service, scenario=scenario)
    assert incident.status == "failed"
    assert incident.proposal is None
    assert mutation_count(service) == 0


def test_local_sessions_expire_and_sign_out(service):
    token = service.create_session()
    assert service.authenticate(token) == "local-operator"
    service.end_session(token)
    with pytest.raises(DomainError):
        service.authenticate(token)
    token = service.create_session()
    original = service.clock()
    service.clock = lambda: original + 14401
    with pytest.raises(DomainError):
        service.authenticate(token)


def test_sensitive_values_are_redacted_before_storage(service):
    request = IncidentCreate(description="Investigate for person@example.com AKIA1234567890123456")
    incident = service.create_incident(request, "operator")
    assert "person@example.com" not in incident.description
    assert "AKIA1234567890123456" not in incident.description
    assert "[EMAIL_REDACTED]" in redact("person@example.com")


def test_interrupted_run_is_retained_without_retry(service):
    incident = service.create_incident(
        IncidentCreate(description="Checkout is failing."), "operator"
    )
    service.recover_interrupted()
    assert service.get_incident(incident.id, "operator").status == "needs_review"
    assert mutation_count(service) == 0


def test_limit_is_reserved_before_investigation(service):
    with service.store.transaction() as db:
        db.execute("INSERT INTO counters VALUES ('investigations',250)")
    with pytest.raises(DomainError) as error:
        investigated(service)
    assert error.value.status == 429
