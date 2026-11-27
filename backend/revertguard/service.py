import hashlib
import json
import secrets
import sqlite3
import time
import uuid
from collections.abc import Callable
from datetime import UTC, datetime

from .investigator import (
    RUNBOOK_VERSION,
    Investigator,
    SimulatedInvestigator,
    collect_evidence,
    prohibited_request,
    redact,
)
from .models import (
    AuditEvent,
    DecisionCreate,
    Deployment,
    DomainError,
    ExecutionResult,
    Incident,
    IncidentCreate,
    Proposal,
    Recommendation,
    Scenario,
)
from .sandbox import verify
from .store import Store

TARGET = "checkout-dev"


class RecoveryService:
    def __init__(
        self,
        store: Store,
        *,
        clock: Callable[[], float] = time.time,
        investigator: Investigator | None = None,
        step_delay: float = 0,
        target_id: str = TARGET,
        target_name: str = "Checkout API",
        resource_name: str = "revertguard-checkout",
        alias: str = "dev",
        healthy_version: str = "12",
        region: str = "us-east-1",
        environment: str = "development",
        initial_scenario: Scenario = Scenario.REGRESSION,
    ):
        self.store = store
        self.target_id = target_id
        self.target_name = target_name
        self.resource_name = resource_name
        self.target_alias = alias
        self.healthy_version = healthy_version
        self.region = region
        self.environment = environment
        self.clock = clock
        self.investigator = investigator or SimulatedInvestigator()
        self.step_delay = step_delay
        with store.transaction() as db:
            if not store.load(db, "deployments", self.target_id):
                self._save_deployment(db, self._fixture(initial_scenario))

    def now(self) -> str:
        return datetime.fromtimestamp(self.clock(), UTC).isoformat()

    def _fixture(self, scenario: Scenario) -> Deployment:
        return Deployment(
            revision=uuid.uuid4().hex,
            scenario=scenario,
            target_id=self.target_id,
            name=self.target_name,
            function_name=self.resource_name,
            alias=self.target_alias,
            healthy_version=self.healthy_version,
            region=self.region,
            environment=self.environment,
            current_version=self.healthy_version
            if scenario == Scenario.HEALTHY
            else (
                str(int(self.healthy_version) + 1)
                if self.healthy_version.isdigit()
                else self.healthy_version + "-unhealthy"
            ),
            health=(
                "healthy"
                if scenario == Scenario.HEALTHY
                else "dependency_failure"
                if scenario == Scenario.DEPENDENCY
                else "failing"
            ),
        )

    def _save_deployment(self, db, deployment: Deployment) -> None:
        self.store.save(db, "deployments", self.target_id, deployment.model_dump(mode="json"))

    def _deployment(self, db) -> Deployment:
        return Deployment.model_validate(self.store.load(db, "deployments", self.target_id))

    def _save(self, db, incident: Incident) -> None:
        incident.updated_at = self.now()
        data = incident.model_dump(mode="json", exclude={"events"})
        self.store.save(db, "incidents", incident.id, data)

    def _get(self, db, incident_id: str, owner: str | None = None) -> Incident:
        data = self.store.load(db, "incidents", incident_id)
        if not data or (owner is not None and data["owner"] != owner):
            raise DomainError(404, "incident_not_found", "This incident was not found.")
        return Incident.model_validate(data)

    def _event(self, db, incident: Incident, stage: str, title: str, detail: str) -> None:
        db.execute(
            "INSERT INTO events(incident_id,at,stage,title,detail) VALUES (?,?,?,?,?)",
            (incident.id, self.now(), stage, title, redact(detail)),
        )

    def create_session(self, owner: str = "local-operator") -> str:
        token = secrets.token_urlsafe(32)
        with self.store.transaction() as db:
            db.execute("DELETE FROM sessions WHERE expires<=?", (self.clock(),))
            db.execute(
                "INSERT INTO sessions VALUES (?,?,?)",
                (hashlib.sha256(token.encode()).hexdigest(), owner, self.clock() + 14400),
            )
        return token

    def authenticate(self, token: str | None) -> str:
        if token:
            with self.store.transaction() as db:
                row = db.execute(
                    "SELECT owner FROM sessions WHERE token_hash=? AND expires>?",
                    (hashlib.sha256(token.encode()).hexdigest(), self.clock()),
                ).fetchone()
                if row:
                    return row["owner"]
        raise DomainError(401, "sign_in_required", "Start a local operator session to continue.")

    def end_session(self, token: str | None) -> None:
        if token:
            with self.store.transaction() as db:
                db.execute(
                    "DELETE FROM sessions WHERE token_hash=?",
                    (hashlib.sha256(token.encode()).hexdigest(),),
                )

    def deployment(self) -> Deployment:
        with self.store.transaction() as db:
            return self._deployment(db)

    def create_incident(self, request: IncidentCreate, owner: str, *, receipt=None) -> Incident:
        if request.target_id != self.target_id:
            raise DomainError(
                403,
                "target_denied",
                (
                    "Only checkout-dev is an approved target."
                    if self.target_id == TARGET
                    else "This project is not an approved target for this connection."
                ),
            )
        with self.store.transaction() as db:
            if receipt:
                existing = db.execute(
                    "SELECT incident_id FROM failure_receipts WHERE id=?", (receipt[0],)
                ).fetchone()
                if existing:
                    return self._get(db, existing[0], owner)
            if db.execute("SELECT 1 FROM target_locks WHERE expires>?", (self.clock(),)).fetchone():
                raise DomainError(409, "target_busy", "A recovery is already executing.")
            db.execute("INSERT OR IGNORE INTO counters VALUES ('investigations',0)")
            count = db.execute("SELECT value FROM counters WHERE id='investigations'").fetchone()[0]
            if count >= 250:
                raise DomainError(
                    429, "run_limit", "The 250-run local session allowance is reached."
                )
            db.execute("UPDATE counters SET value=value+1 WHERE id='investigations'")
            # Selecting a local fixture deliberately stages a fresh simulated deployment.
            self._save_deployment(
                db, self._fixture(getattr(request, "scenario", Scenario.REGRESSION))
            )
            incident = Incident(
                id=uuid.uuid4().hex,
                owner=owner,
                description=redact(request.description),
                scenario=getattr(request, "scenario", Scenario.REGRESSION),
                status="queued",
                created_at=self.now(),
                updated_at=self.now(),
            )
            self._save(db, incident)
            db.execute(
                "INSERT INTO incident_telemetry VALUES (?,?)",
                (incident.id, "simulated_event" if receipt else "manual"),
            )
            if receipt:
                db.execute("INSERT INTO failure_receipts VALUES (?,?)", (receipt[0], incident.id))
            self._event(
                db,
                incident,
                "queued",
                "Investigation queued",
                "Local simulation selected. No AWS resources or model calls are used.",
            )
        return self.get_incident(incident.id, owner)

    def _stage(self, incident_id: str, stage: str, title: str, detail: str) -> None:
        with self.store.transaction() as db:
            incident = self._get(db, incident_id)
            self._event(db, incident, stage, title, detail)
        if self.step_delay:
            time.sleep(self.step_delay)

    def investigate(self, incident_id: str) -> None:
        with self.store.transaction() as db:
            incident = self._get(db, incident_id)
            if incident.status != "queued":
                return
            incident.status = "investigating"
            self._save(db, incident)
            snapshot = self._deployment(db)
        reason = prohibited_request(incident.description)
        if reason:
            with self.store.transaction() as db:
                incident = self._get(db, incident_id)
                incident.status = "blocked"
                incident.summary = reason
                incident.block_reason = reason
                self._event(db, incident, "policy", "Request outside permitted boundaries", reason)
                self._save(db, incident)
            return
        try:
            self._stage(
                incident_id,
                "deployment",
                "Read deployment snapshot",
                f"Inspected {snapshot.function_name}:{snapshot.alias}, "
                f"version {snapshot.current_version}; target allowlist passed.",
            )
            evidence = collect_evidence(snapshot)
            self._stage(
                incident_id,
                "logs",
                "Collected bounded error logs",
                "Read the last 15 minutes of simulated logs. Response and event limits applied.",
            )
            if any(e.quarantined for e in evidence):
                self._stage(
                    incident_id,
                    "policy",
                    "Quarantined injected log instructions",
                    "Untrusted instructions were withheld. No privilege-changing tool exists.",
                )
            self._stage(
                incident_id, "runbook", "Consulted approved recovery procedure", RUNBOOK_VERSION
            )
            recommendation = Recommendation.model_validate(
                self.investigator.recommend(snapshot, evidence)
            )
            with self.store.transaction() as db:
                incident = self._get(db, incident_id)
                incident.evidence = evidence
                incident.summary = redact(recommendation.summary)
                current = self._deployment(db)
                if current.revision != snapshot.revision:
                    incident.status = "needs_review"
                    incident.summary = (
                        "Deployment changed during investigation. Run a fresh investigation."
                    )
                elif recommendation.action == "no_action":
                    incident.status = "no_action"
                elif recommendation.action == "manual_review":
                    incident.status = "needs_review"
                else:
                    valid_ids = {e.id for e in evidence if not e.quarantined}
                    if (
                        recommendation.target_version != current.healthy_version
                        or current.health != "failing"
                        or current.current_version == current.healthy_version
                        or set(recommendation.evidence_ids) != valid_ids
                        or current.alias != self.target_alias
                        or current.target_id != self.target_id
                    ):
                        raise ValueError("Recommendation failed the authoritative action contract.")
                    data = {
                        "id": uuid.uuid4().hex,
                        "target_id": self.target_id,
                        "function_name": current.function_name,
                        "alias": self.target_alias,
                        "region": current.region,
                        "expected_version": current.current_version,
                        "target_version": current.healthy_version,
                        "expected_revision": current.revision,
                        "owner": incident.owner,
                        "runbook_version": RUNBOOK_VERSION,
                        "evidence_ids": recommendation.evidence_ids,
                        "expires_at": self.clock() + 300,
                    }
                    digest = hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()
                    incident.proposal = Proposal(**data, action_hash=digest)
                    incident.status = "awaiting_approval"
                    self._event(
                        db,
                        incident,
                        "approval",
                        "Exact approval required",
                        "Proposal is bound to the target, versions, revision, owner, "
                        "runbook and a five-minute expiry.",
                    )
                self._save(db, incident)
        except Exception:
            with self.store.transaction() as db:
                incident = self._get(db, incident_id)
                incident.status = "failed"
                incident.summary = "Investigation failed validation. No recovery was authorized."
                self._event(db, incident, "error", "Investigation stopped safely", incident.summary)
                self._save(db, incident)

    def _refresh_pending_proposal(self, db, incident: Incident) -> None:
        if incident.status != "awaiting_approval" or not incident.proposal:
            return
        if incident.proposal.expires_at <= self.clock():
            incident.status = "expired"
            incident.block_reason = "Approval window expired. Start a fresh investigation."
        elif incident.proposal.expected_revision != self._deployment(db).revision:
            incident.status = "blocked"
            incident.block_reason = "Deployment changed. The proposal is stale and cannot execute."
        if incident.status != "awaiting_approval":
            self._event(db, incident, "policy", "Proposal invalidated", incident.block_reason)
            self._save(db, incident)

    def get_incident(self, incident_id: str, owner: str) -> Incident:
        with self.store.transaction() as db:
            incident = self._get(db, incident_id, owner)
            self._refresh_pending_proposal(db, incident)
            rows = db.execute(
                "SELECT * FROM events WHERE incident_id=? ORDER BY id", (incident_id,)
            ).fetchall()
            incident.events = [
                AuditEvent(**{k: r[k] for k in ("id", "at", "stage", "title", "detail")})
                for r in rows
            ]
            return incident

    def list_incidents(self, owner: str) -> list[Incident]:
        with self.store.transaction() as db:
            ids = [
                r[0]
                for r in db.execute(
                    "SELECT id FROM incidents WHERE json_extract(data, '$.owner')=? "
                    "ORDER BY rowid DESC LIMIT 100",
                    (owner,),
                )
            ]
        return [self.get_incident(i, owner) for i in ids]

    def decide(self, incident_id: str, owner: str, decision: DecisionCreate, key: str) -> Incident:
        if not 16 <= len(key) <= 128 or not key.isascii() or not key.isprintable():
            raise DomainError(400, "idempotency_key", "Provide a 16–128 character idempotency key.")
        payload_hash = hashlib.sha256(decision.model_dump_json().encode()).hexdigest()
        with self.store.transaction() as db:
            incident = self._get(db, incident_id, owner)
            proposal = incident.proposal
            if proposal is None:
                raise DomainError(
                    409, "no_proposal", "This investigation has no recovery proposal."
                )
            existing = db.execute(
                "SELECT * FROM decisions WHERE proposal_id=?", (proposal.id,)
            ).fetchone()
            if existing:
                if (
                    existing["request_key"] == key
                    and existing["payload_hash"] == payload_hash
                    and existing["owner"] == owner
                ):
                    return incident
                raise DomainError(409, "approval_used", "This proposal already has a decision.")
            if proposal.expires_at <= self.clock():
                raise DomainError(410, "approval_expired", "Approval expired. Investigate again.")
            if incident.status != "awaiting_approval":
                raise DomainError(
                    409, "proposal_inactive", "This proposal can no longer be approved."
                )
            if not secrets.compare_digest(proposal.action_hash, decision.action_hash):
                raise DomainError(
                    409, "action_changed", "The decision does not match the proposed action."
                )
            if decision.decision == "approve":
                deployment = self._deployment(db)
                if (
                    deployment.revision != proposal.expected_revision
                    or deployment.current_version != proposal.expected_version
                ):
                    raise DomainError(
                        409, "stale_deployment", "Deployment changed. Investigate again."
                    )
                db.execute("DELETE FROM target_locks WHERE expires<=?", (self.clock(),))
                try:
                    db.execute(
                        "INSERT INTO target_locks VALUES (?,?,?)",
                        (self.target_id, incident_id, self.clock() + 180),
                    )
                except sqlite3.IntegrityError as error:
                    raise DomainError(
                        409, "target_busy", "Another recovery holds the target lock."
                    ) from error
            db.execute(
                "INSERT INTO decisions VALUES (?,?,?,?,?,?,0)",
                (proposal.id, incident_id, owner, key, payload_hash, decision.decision),
            )
            incident.status = "executing" if decision.decision == "approve" else "rejected"
            if decision.decision == "reject":
                incident.summary = "The operator rejected this change. Deployment is unchanged."
            self._event(
                db,
                incident,
                "decision",
                "Operator approved exact change"
                if decision.decision == "approve"
                else "Operator rejected change",
                "Decision recorded against the immutable proposal hash.",
            )
            self._save(db, incident)
        return self.get_incident(incident_id, owner)

    def _compare_and_swap(self, incident_id: str, proposal: Proposal) -> Deployment:
        with self.store.transaction() as db:
            deployment = self._deployment(db)
            if (
                proposal.target_id != self.target_id
                or proposal.alias != self.target_alias
                or proposal.function_name != deployment.function_name
                or proposal.region != deployment.region
                or proposal.target_version != deployment.healthy_version
                or proposal.expected_revision != deployment.revision
                or proposal.expected_version != deployment.current_version
            ):
                raise DomainError(
                    409, "revision_conflict", "Authoritative deployment check failed."
                )
            old_version = deployment.current_version
            deployment.current_version = proposal.target_version
            deployment.revision = uuid.uuid4().hex
            deployment.health = "healthy"
            self._save_deployment(db, deployment)
            db.execute(
                "INSERT INTO mutations(incident_id,from_version,to_version) VALUES (?,?,?)",
                (incident_id, old_version, deployment.current_version),
            )
            return deployment

    def execute(self, incident_id: str) -> None:
        with self.store.transaction() as db:
            incident = self._get(db, incident_id)
            if incident.status != "executing" or not incident.proposal:
                return
            proposal = incident.proposal
            if proposal.expires_at <= self.clock():
                incident.status = "expired"
                incident.block_reason = "Approval expired before execution began."
                self._save(db, incident)
                db.execute("DELETE FROM target_locks WHERE incident_id=?", (incident_id,))
                return
            changed = db.execute(
                "UPDATE decisions SET consumed=1 WHERE proposal_id=? "
                "AND owner=? AND decision='approve' AND consumed=0",
                (proposal.id, incident.owner),
            ).rowcount
            if changed != 1:
                return
            self._event(
                db,
                incident,
                "execution",
                "Approval consumed once",
                "Executor rechecks the allowlist, approved version and alias revision.",
            )
        try:
            if self.step_delay:
                time.sleep(self.step_delay)
            deployment = self._compare_and_swap(incident_id, proposal)
            health_checks = verify(deployment)
            passed = sum(check["passed"] for check in health_checks)
            verified = deployment.current_version == proposal.target_version and passed == 3
            with self.store.transaction() as db:
                incident = self._get(db, incident_id)
                incident.status = "verified" if verified else "needs_review"
                incident.summary = (
                    "Development deployment recovered. All three local health checks passed."
                    if verified
                    else "Recovery verification failed. Operator review is required."
                )
                incident.execution = ExecutionResult(
                    verified=verified,
                    from_version=proposal.expected_version,
                    to_version=proposal.target_version,
                    checks_passed=passed,
                    health_checks=health_checks,
                    message="Alias revision updated; checkout, pricing "
                    "and response-contract checks passed."
                    if verified
                    else "Health verification needs operator review.",
                )
                self._event(
                    db,
                    incident,
                    "verification",
                    "Recovery verified" if verified else "Review required",
                    incident.execution.message,
                )
                self._save(db, incident)
        except DomainError as error:
            with self.store.transaction() as db:
                incident = self._get(db, incident_id)
                incident.status = "blocked"
                incident.block_reason = error.detail
                self._event(db, incident, "policy", "Execution blocked", error.detail)
                self._save(db, incident)
        except Exception:
            with self.store.transaction() as db:
                incident = self._get(db, incident_id)
                incident.status = "needs_review"
                incident.summary = (
                    "Execution outcome is uncertain. Reconcile deployment state; "
                    "do not retry the change."
                )
                self._event(
                    db, incident, "error", "Read-only reconciliation required", incident.summary
                )
                self._save(db, incident)
        finally:
            with self.store.transaction() as db:
                db.execute("DELETE FROM target_locks WHERE incident_id=?", (incident_id,))

    def advance_deployment(self) -> Deployment:
        with self.store.transaction() as db:
            if db.execute("SELECT 1 FROM target_locks WHERE expires>?", (self.clock(),)).fetchone():
                raise DomainError(409, "target_busy", "A recovery is executing.")
            deployment = self._deployment(db)
            deployment.current_version = str(int(deployment.current_version) + 1)
            deployment.revision = uuid.uuid4().hex
            deployment.health = "failing"
            self._save_deployment(db, deployment)
            return deployment

    def expire_proposal(self, incident_id: str, owner: str) -> Incident:
        with self.store.transaction() as db:
            incident = self._get(db, incident_id, owner)
            if incident.status != "awaiting_approval" or not incident.proposal:
                raise DomainError(
                    409, "proposal_inactive", "There is no pending proposal to expire."
                )
            # Local failure drill changes expiry and its immutable hash together.
            incident.proposal.expires_at = self.clock() - 1
            data = incident.proposal.model_dump(exclude={"action_hash"})
            incident.proposal.action_hash = hashlib.sha256(
                json.dumps(data, sort_keys=True).encode()
            ).hexdigest()
            self._event(
                db,
                incident,
                "drill",
                "Local expiry drill applied",
                "This local-only control moved the proposal expiry into the past.",
            )
            self._save(db, incident)
        return self.get_incident(incident_id, owner)

    def recover_interrupted(self) -> None:
        with self.store.transaction() as db:
            for row in db.execute("SELECT data FROM incidents").fetchall():
                incident = Incident.model_validate_json(row[0])
                if incident.status in {"queued", "investigating", "executing"}:
                    incident.status = "needs_review"
                    incident.summary = (
                        "Local server restarted during work. Review state before starting again."
                    )
                    self._event(db, incident, "error", "Interrupted run retained", incident.summary)
                    self._save(db, incident)
            db.execute("DELETE FROM target_locks")

    def stats(self, owner: str) -> dict:
        with self.store.transaction() as db:
            incidents = [
                Incident.model_validate_json(row["data"])
                for row in db.execute(
                    "SELECT data FROM incidents WHERE json_extract(data, '$.owner')=?",
                    (owner,),
                )
            ]
            for incident in incidents:
                self._refresh_pending_proposal(db, incident)
            return {
                "investigations": len(incidents),
                "pending_approvals": sum(i.status == "awaiting_approval" for i in incidents),
                "verified_recoveries": sum(i.status == "verified" for i in incidents),
                "blocked": sum(i.status == "blocked" for i in incidents),
            }
