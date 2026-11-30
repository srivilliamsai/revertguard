import hashlib
import secrets
import time
import uuid
from datetime import UTC, datetime

from botocore.exceptions import BotoCoreError, ClientError

from ..investigator import RUNBOOK_VERSION, redact
from ..models import (
    AuditEvent,
    DecisionCreate,
    DomainError,
    ExecutionResult,
    Incident,
    Proposal,
)
from .contracts import proposal_hash, validate_proposal

EXECUTION_LEASE_SECONDS = 150


class CloudRecoveryService:
    """Cloud controller. The API, investigator and executor run with distinct IAM roles."""

    def __init__(
        self,
        settings,
        store,
        target,
        guardrails=None,
        investigator=None,
        clock=time.time,
        *,
        request_guardrails,
    ):
        self.settings = settings
        self.target_id = getattr(settings, "target_id", "checkout-dev")
        self.connected = hasattr(settings, "project_key")
        self.runbook_version = "connected-recovery/1.0" if self.connected else RUNBOOK_VERSION
        self.check_names = (
            {check.name for check in target.project.health_checks}
            if self.connected
            else {"checkout", "pricing", "contract"}
        )
        self.store = store
        self.target = target
        self.guardrails = guardrails
        self.request_guardrails = request_guardrails
        self.investigator = investigator
        self.clock = clock

    def control_checks(self):
        checks = (
            self.target.control_checks()
            if self.connected
            else self.target.checks(self.settings.healthy_version)
        )
        if (
            len(checks) != len(self.check_names)
            or {row["name"] for row in checks} != self.check_names
            or not all(
                row["passed"] and row["version"] == self.settings.healthy_version for row in checks
            )
        ):
            raise DomainError(
                409, "unhealthy_control", "The saved healthy release failed its required checks."
            )
        return checks

    def context_current(self, item):
        return not self.connected or item.get("project_revision") == self.settings.project_revision

    def now(self):
        return datetime.fromtimestamp(self.clock(), UTC).isoformat()

    @staticmethod
    def incident(record):
        return Incident.model_validate(
            {k: v for k, v in record.items() if k in Incident.model_fields}
        )

    def load(self, incident_id, owner=None):
        item = self.store.get(f"INC#{incident_id}")
        if not item or (owner is not None and item["owner"] != owner):
            raise DomainError(404, "incident_not_found", "This incident was not found.")
        return item

    def event(self, item, stage, title, detail):
        events = item.setdefault("events", [])
        events.append(
            AuditEvent(
                id=len(events) + 1,
                at=self.now(),
                stage=stage,
                title=title,
                detail=redact(detail)[:1500],
            ).model_dump()
        )
        item["updated_at"] = self.now()

    def save(self, item):
        self.store.replace(f"INC#{item['id']}", item, item["version"])
        item["version"] += 1

    def save_and_unlock(self, item):
        """Commit the final state and release only this incident's lock together."""
        self.store.transact(
            [
                self.store.put_op(f"INC#{item['id']}", item, item["version"]),
                {
                    "Delete": {
                        "TableName": self.store.table_name,
                        "Key": self.store.encode({"pk": f"LOCK#{self.target_id}"}),
                        "ConditionExpression": (
                            "attribute_not_exists(pk) OR "
                            "(incident_id = :id AND attribute_not_exists(uncertain))"
                        ),
                        "ExpressionAttributeValues": self.store.encode({":id": item["id"]}),
                    }
                },
            ]
        )
        item["version"] += 1

    @staticmethod
    def matches_approval(record, item, proposal):
        return (
            record is not None
            and record.get("decision") == "approve"
            and record.get("incident_id") == item["id"]
            and record.get("owner") == proposal.owner == item["owner"]
            and record.get("action_hash") == proposal.action_hash
        )

    def close_undispatched_execution(self, item):
        """Fence an expired queue entry or worker before releasing its target lock."""
        phase = item.get("execution_phase")
        if (
            item["status"] not in {"executing", "needs_review"}
            or phase not in {None, "queued", "claimed"}
            or item.get("execution") is not None
            or item.get("cache_invalidation_pending")
            or not item.get("lease_until")
            or not item.get("proposal")
            or not self.context_current(item)
        ):
            return item
        proposal = Proposal.model_validate(item["proposal"])
        now = self.clock()
        expired = proposal.expires_at <= now
        lease_elapsed = item["lease_until"] <= now
        if not lease_elapsed and (not expired or phase == "claimed"):
            return item
        decision = self.store.get(f"DECISION#{proposal.id}")
        if proposal.target_id != self.target_id or not self.matches_approval(
            decision, item, proposal
        ):
            return item
        consumed = decision.get("consumed")
        # Older records used the decision's consumption flag before persisting the receipt.
        if consumed is True:
            if phase == "queued" or not lease_elapsed:
                return item
        elif consumed is not False or phase == "claimed":
            return item
        lock = self.store.get(f"LOCK#{self.target_id}")
        if not lock or lock.get("incident_id") != item["id"] or "uncertain" in lock:
            return item

        message = (
            "Approval expired before deployment dispatch."
            if expired
            else "Execution stopped before dispatch. A new investigation can be approved."
        )
        item.update(
            status="expired" if expired else "needs_review",
            execution_phase="cancelled",
            summary=message,
            block_reason=message if expired else None,
        )
        self.event(item, "error", "Execution closed before dispatch", message)
        try:
            # The worker must persist dispatch against this same incident version.
            self.save_and_unlock(item)
        except DomainError:
            return self.load(item["id"], item["owner"])
        return item

    def deployment(self):
        return self.target.snapshot()

    def record_verified_snapshot(self, item, proposal, revision):
        item["deployment_snapshot"] = (item.get("deployment_snapshot") or {}) | {
            "health": "healthy",
            "current_version": proposal.target_version,
            "healthy_version": proposal.target_version,
            "revision": revision,
        }
        item["deployment_observed_at"] = self.now()

    def create_incident(self, request, owner, *, receipt=None):
        if request.target_id != self.target_id:
            raise DomainError(403, "target_denied", "Only checkout-dev is an approved target.")
        if receipt:
            existing = self.store.get(receipt[0])
            if existing:
                return self.incident(self.load(existing["incident_id"], owner))
        item = Incident(
            id=uuid.uuid4().hex,
            owner=owner,
            description=redact(request.description),
            scenario="regression",
            status="queued",
            created_at=self.now(),
            updated_at=self.now(),
        ).model_dump(mode="json")
        item["origin"] = "automatic" if receipt else "manual"
        item["model_attempted"] = False
        if self.connected:
            item["project_revision"] = self.settings.project_revision
        self.event(
            item, "queued", "Investigation queued", "A bounded AWS investigation was requested."
        )
        if receipt:
            receipt = (receipt[0], receipt[1] | {"incident_id": item["id"]})
            if not self.store.enqueue_incident(item, self.settings.run_limit, receipt):
                return self.incident(self.load(self.store.get(receipt[0])["incident_id"], owner))
        else:
            self.store.enqueue_incident(item, self.settings.run_limit)
        return self.incident(item)

    def get_incident(self, incident_id, owner):
        item = self.load(incident_id, owner)
        if item["status"] == "awaiting_approval" and not self.context_current(item):
            item.update(
                status="blocked", block_reason="Project configuration changed. Investigate again."
            )
            self.event(item, "policy", "Project configuration changed", item["block_reason"])
            try:
                self.save(item)
            except DomainError:
                item = self.load(incident_id, owner)
        if item["status"] == "awaiting_approval":
            proposal = Proposal.model_validate(item["proposal"])
            if proposal.expires_at <= self.clock():
                item.update(
                    status="expired", block_reason="Approval window expired. Investigate again."
                )
            elif self.target.alias()["RevisionId"] != proposal.expected_revision:
                item.update(status="blocked", block_reason="Deployment changed. Investigate again.")
            if item["status"] != "awaiting_approval":
                self.event(item, "policy", "Proposal invalidated", item["block_reason"])
                try:
                    self.save(item)
                except DomainError:
                    item = self.load(incident_id, owner)
        item = self.close_undispatched_execution(item)
        if (
            item["status"] in {"investigating", "executing"}
            and item.get("lease_until", 0) <= self.clock()
        ):
            item.update(
                status="needs_review",
                summary="Work was interrupted. Review the recorded state before retrying.",
            )
            self.event(item, "error", "Interrupted operation", item["summary"])
            try:
                self.save(item)
            except DomainError:
                item = self.load(incident_id, owner)
        if item["status"] == "needs_review" and item.get("execution"):
            item = self.reconcile_completed_execution(item, owner)
        return self.incident(item)

    def reconcile_completed_execution(self, item, owner):
        """Observe a completed write after propagation; never dispatch another change."""
        try:
            proposal = Proposal.model_validate(item.get("proposal"))
            execution = ExecutionResult.model_validate(item["execution"])
            decision = self.store.get(f"DECISION#{proposal.id}")
            if (
                item.get("cache_invalidation_pending")
                or not self.context_current(item)
                or item["owner"] != owner
                or proposal.owner != owner
                or proposal.target_id != self.target_id
                or proposal.function_name != self.settings.function_name
                or proposal.alias != self.settings.alias
                or proposal.region != self.settings.region
                or proposal.target_version != self.settings.healthy_version
                or proposal.expected_version == proposal.target_version
                or proposal.runbook_version != self.runbook_version
                or set(proposal.evidence_ids) != {"deployment", "errors", "runbook"}
                or not secrets.compare_digest(proposal.action_hash, proposal_hash(proposal))
                or execution.from_version != proposal.expected_version
                or execution.to_version != proposal.target_version
                or not decision
                or decision["incident_id"] != item["id"]
                or decision["owner"] != owner
                or decision["decision"] != "approve"
                or decision["consumed"] is not True
                or not secrets.compare_digest(decision["action_hash"], proposal.action_hash)
            ):
                return item
            before = self.target.alias()
            if (
                before["FunctionVersion"] != proposal.target_version
                or before["RevisionId"] == proposal.expected_revision
            ):
                return item
            checks = self.target.checks(self.settings.alias)
            after = self.target.alias()
            if (
                before["RevisionId"] != after["RevisionId"]
                or after["FunctionVersion"] != proposal.target_version
                or len(checks) != len(self.check_names)
                or {check["name"] for check in checks} != self.check_names
                or not all(
                    check["passed"] and check["version"] == proposal.target_version
                    for check in checks
                )
            ):
                return item
        except BotoCoreError, ClientError, DomainError, ValueError, TypeError, KeyError:
            return item
        item.setdefault("initial_execution", item["execution"])
        item.update(
            status="verified",
            summary="Development recovery verified.",
            execution=ExecutionResult(
                verified=True,
                from_version=proposal.expected_version,
                to_version=proposal.target_version,
                checks_passed=len(checks),
                health_checks=checks,
                message=f"Read-only verification confirmed the release and {len(checks)} checks.",
            ).model_dump(),
        )
        self.event(
            item,
            "verification",
            "Recovery verified after reconciliation",
            f"{len(checks)} fresh checks confirmed the approved version on a stable deployment.",
        )
        self.record_verified_snapshot(item, proposal, after["RevisionId"])
        try:
            self.save_and_unlock(item)
        except DomainError:
            return self.load(item["id"], owner)
        return item

    def list_incidents(self, owner):
        return [self.get_incident(i["id"], owner) for i in self.store.for_owner(owner)[:100]]

    def stats(self, owner):
        items = [self.get_incident(i["id"], owner) for i in self.store.for_owner(owner)]
        return {
            "investigations": len(items),
            "pending_approvals": sum(i.status == "awaiting_approval" for i in items),
            "verified_recoveries": sum(i.status == "verified" for i in items),
            "blocked": sum(i.status == "blocked" for i in items),
        }

    def investigate(self, incident_id):
        item = self.load(incident_id)
        if not self.context_current(item) or item["status"] != "queued":
            return  # Never repeat a possibly billed invocation after a worker crash.
        item.update(status="investigating", lease_until=int(self.clock() + 150))
        try:
            self.save(item)
        except DomainError:
            return
        try:
            item["screening"] = []
            self.screen(item, self.request_guardrails, item["description"], "request")
            snapshot = self.target.snapshot()
            item["deployment_snapshot"] = snapshot.model_dump()
            item["deployment_observed_at"] = self.now()
            if snapshot.health == "unknown":
                item.update(
                    status="needs_review",
                    summary="The running release has unknown health. Review its registration.",
                )
                self.event(item, "deployment", "Deployment needs review", item["summary"])
                self.save(item)
                return
            evidence = self.target.evidence(snapshot)
            for entry in evidence:
                self.screen(item, self.guardrails, entry.content, f"evidence:{entry.id}")
            self.event(
                item,
                "deployment",
                "Read AWS deployment and evidence",
                "Read the development alias, bounded CloudWatch logs and pinned runbook.",
            )
            item["model_attempted"] = True
            recommendation = self.investigator.recommend(item["description"], snapshot, evidence)
            # The browser receives only the screened final response, never a raw agent stream.
            self.screen(
                item, self.guardrails, recommendation.model_dump_json(), "response", source="OUTPUT"
            )
            item.update(
                evidence=[e.model_dump() for e in evidence], summary=redact(recommendation.summary)
            )
            current = self.target.snapshot()
            if current.health == "unknown":
                item.update(
                    status="needs_review", summary="The running release could not be assessed."
                )
            elif current.revision != snapshot.revision:
                item.update(
                    status="needs_review", summary="Deployment changed during investigation."
                )
            elif recommendation.action == "no_action":
                item["status"] = "no_action"
            elif recommendation.action == "manual_review":
                item["status"] = "needs_review"
            else:
                ids = {e.id for e in evidence if not e.quarantined}
                if (
                    recommendation.target_version != self.settings.healthy_version
                    or set(recommendation.evidence_ids) != ids
                    or current.health != "failing"
                    or current.current_version == current.healthy_version
                    or not all(c["passed"] for c in self.control_checks())
                ):
                    raise ValueError("Recommendation did not satisfy the action contract")
                fields = {
                    "id": uuid.uuid4().hex,
                    "target_id": self.target_id,
                    "function_name": self.settings.function_name,
                    "alias": self.settings.alias,
                    "region": self.settings.region,
                    "expected_version": current.current_version,
                    "target_version": self.settings.healthy_version,
                    "expected_revision": current.revision,
                    "owner": item["owner"],
                    "runbook_version": self.runbook_version,
                    "evidence_ids": sorted(ids),
                    "expires_at": float(self.clock() + 300),
                }
                item.update(
                    status="awaiting_approval",
                    proposal=Proposal(**fields, action_hash=proposal_hash(fields)).model_dump(),
                )
                self.event(
                    item,
                    "approval",
                    "Exact approval required",
                    "The proposal binds the owner, target, versions, revision "
                    "and five-minute expiry.",
                )
        except DomainError as error:
            item.update(
                status="blocked" if error.code == "content_blocked" else "failed",
                summary=error.detail,
                block_reason=error.detail,
            )
            self.event(item, "policy", "Investigation stopped safely", error.detail)
        except Exception:
            item.update(
                status="failed",
                summary="Investigation failed validation. No change was authorized.",
            )
            self.event(item, "error", "Investigation stopped safely", item["summary"])
        usage = getattr(self.investigator, "usage", {})
        if item.get("model_attempted") and isinstance(usage, dict):
            item["usage"] = {
                key: value
                for key, value in usage.items()
                if key in {"inputTokens", "outputTokens"} and type(value) is int and value >= 0
            }
        self.save(item)

    @staticmethod
    def screen(item, guardrail, text, checkpoint, *, source="INPUT"):
        assessment = {"checkpoint": checkpoint, "outcome": "unavailable"}
        item["screening"].append(assessment)
        try:
            if source == "INPUT":
                guardrail.check(text)
            else:
                guardrail.check(text, source=source)
            assessment["outcome"] = "passed"
        except DomainError as error:
            assessment["outcome"] = "blocked" if error.code == "content_blocked" else "unavailable"
            raise

    def decide(self, incident_id, owner, decision: DecisionCreate, key):
        if not 16 <= len(key) <= 128 or not key.isascii() or not key.isprintable():
            raise DomainError(400, "idempotency_key", "Provide a 16–128 character idempotency key.")
        item = self.load(incident_id, owner)
        if not self.context_current(item):
            raise DomainError(
                409, "project_changed", "Project configuration changed. Investigate again."
            )
        if not item.get("proposal"):
            raise DomainError(409, "no_proposal", "This investigation has no recovery proposal.")
        proposal = Proposal.model_validate(item["proposal"])
        payload_hash = hashlib.sha256(decision.model_dump_json().encode()).hexdigest()
        existing = self.store.get(f"DECISION#{proposal.id}")
        if existing:
            if (
                existing["request_key"] == key
                and existing["payload_hash"] == payload_hash
                and existing["owner"] == owner
            ):
                return self.get_incident(incident_id, owner)
            raise DomainError(409, "approval_used", "This proposal already has a decision.")
        if item["status"] != "awaiting_approval":
            raise DomainError(409, "proposal_inactive", "This proposal is no longer active.")
        if not secrets.compare_digest(proposal.action_hash, decision.action_hash):
            raise DomainError(
                409, "action_changed", "The decision does not match the proposed action."
            )
        validate_proposal(proposal, self.settings, owner, self.clock(), self.target.snapshot())
        approve = decision.decision == "approve"
        item["status"] = "executing" if approve else "rejected"
        if approve:
            lock = self.store.get(f"LOCK#{self.target_id}")
            if lock and lock.get("incident_id") and "uncertain" not in lock:
                previous = self.store.get(f"INC#{lock['incident_id']}")
                if previous:
                    self.close_undispatched_execution(previous)
            item["execution_phase"] = "queued"
            item["lease_until"] = int(self.clock() + EXECUTION_LEASE_SECONDS)
        self.event(
            item,
            "decision",
            "Operator approved exact change" if approve else "Operator rejected change",
            "An authenticated operator decision was recorded against the immutable action hash.",
        )
        record = {
            "incident_id": incident_id,
            "owner": owner,
            "request_key": key,
            "payload_hash": payload_hash,
            "action_hash": proposal.action_hash,
            "decision": decision.decision,
            "consumed": False,
        }
        operations = [
            self.store.put_op(f"INC#{incident_id}", item, item["version"]),
            self.store.put_op(f"DECISION#{proposal.id}", record),
        ]
        if approve:
            # No timed lock stealing: an uncertain execution requires explicit reconciliation.
            lock = {
                "pk": f"LOCK#{self.target_id}",
                "incident_id": incident_id,
                "lease_until": item["lease_until"],
            }
            operations.extend(
                [
                    {
                        "Put": {
                            "TableName": self.store.table_name,
                            "Item": self.store.encode(lock),
                            "ConditionExpression": "attribute_not_exists(pk)",
                        }
                    },
                    self.store.put_op(
                        f"JOB#execute#{incident_id}",
                        {"kind": "execute", "incident_id": incident_id},
                    ),
                ]
            )
        self.store.transact(operations)
        return self.get_incident(incident_id, owner)

    def execute(self, incident_id):
        item = self.close_undispatched_execution(self.load(incident_id))
        if (
            not self.context_current(item)
            or item["status"] != "executing"
            or item.get("execution_phase") not in {None, "queued"}
            or item.get("execution") is not None
            or item.get("lease_until", 0) <= self.clock()
            or not item.get("proposal")
        ):
            return
        proposal = Proposal.model_validate(item["proposal"])
        record = self.store.get(f"DECISION#{proposal.id}")
        if not self.matches_approval(record, item, proposal) or record.get("consumed") is not False:
            return
        if proposal.expires_at <= self.clock():
            self.close_undispatched_execution(item)
            return
        record["consumed"] = True
        item["execution_phase"] = "claimed"
        item["lease_until"] = int(self.clock() + EXECUTION_LEASE_SECONDS)
        self.event(
            item,
            "execution",
            "Approval consumed once",
            "Executor will recheck the alias RevisionId.",
        )
        try:
            self.store.transact(
                [
                    self.store.put_op(f"DECISION#{proposal.id}", record, record["version"]),
                    self.store.put_op(f"INC#{incident_id}", item, item["version"]),
                    {
                        "Update": {
                            "TableName": self.store.table_name,
                            "Key": self.store.encode({"pk": f"LOCK#{self.target_id}"}),
                            "ConditionExpression": (
                                "incident_id = :id AND attribute_not_exists(uncertain)"
                            ),
                            "UpdateExpression": "SET lease_until = :lease",
                            "ExpressionAttributeValues": self.store.encode(
                                {":id": incident_id, ":lease": item["lease_until"]}
                            ),
                        }
                    },
                ]
            )
        except DomainError:
            return
        item["version"] += 1
        release_lock = False
        dispatched = False
        acknowledged = False
        try:
            validate_proposal(
                proposal, self.settings, item["owner"], self.clock(), self.target.snapshot()
            )
            if not all(c["passed"] for c in self.control_checks()):
                raise DomainError(
                    409, "unhealthy_control", "The approved version failed its health checks."
                )
            if proposal.expires_at <= self.clock():
                raise DomainError(
                    410, "approval_expired", "Approval expired before alias dispatch."
                )

            def before_dispatch():
                nonlocal dispatched
                item["execution_phase"] = "dispatch_started"
                if self.connected and self.target.project.connection.kind == "cloudfront":
                    item["cache_invalidation_pending"] = True
                item["execution"] = ExecutionResult(
                    verified=False,
                    from_version=proposal.expected_version,
                    to_version=proposal.target_version,
                    checks_passed=0,
                    health_checks=[],
                    message="Dispatch outcome is uncertain. Read-only reconciliation is required.",
                ).model_dump()
                # The receipt and version check precede the first provider mutation.
                self.save(item)
                if proposal.expires_at <= self.clock():
                    raise DomainError(410, "approval_expired", "Approval expired before dispatch.")
                if item["lease_until"] <= self.clock():
                    raise DomainError(
                        409, "execution_interrupted", "Execution lease ended before dispatch."
                    )
                dispatched = True

            result = self.target.rollback(proposal, before_dispatch=before_dispatch)
            acknowledged = True
            item.pop("cache_invalidation_pending", None)
            item["execution"]["message"] = (
                "Provider accepted the rollback. Verification is pending."
            )
            self.save(item)
            current = self.target.alias()
            checks = self.target.checks(self.settings.alias)
            stable = self.target.alias()
            verified = (
                result["FunctionVersion"] == proposal.target_version
                and current["RevisionId"] == result["RevisionId"] == stable["RevisionId"]
                and stable["FunctionVersion"] == proposal.target_version
                and {c["name"] for c in checks} == self.check_names
                and len(checks) == len(self.check_names)
                and all(c["passed"] and c["version"] == proposal.target_version for c in checks)
            )
            item.update(
                status="verified" if verified else "needs_review",
                summary="Development recovery verified."
                if verified
                else "Recovery requires operator review.",
                execution=ExecutionResult(
                    verified=verified,
                    from_version=proposal.expected_version,
                    to_version=proposal.target_version,
                    checks_passed=sum(c["passed"] for c in checks),
                    health_checks=checks,
                    message=f"Deployment revision and {len(checks)} health checks verified."
                    if verified
                    else "Verification failed; review the current deployment.",
                ).model_dump(),
            )
            self.event(
                item,
                "verification",
                "Recovery verified" if verified else "Review required",
                item["summary"],
            )
            release_lock = verified
            if verified:
                self.record_verified_snapshot(item, proposal, stable["RevisionId"])
        except Exception as error:
            # Only the primary deployment write can definitively reject a dispatched operation.
            rejected = (
                not acknowledged
                and isinstance(error, ClientError)
                and error.operation_name
                in {"UpdateAlias", "UpdateService", "CreateDeployment", "UpdateDistribution"}
                and error.response["Error"]["Code"]
                in {
                    "PreconditionFailedException",
                    "PreconditionFailed",
                    "InvalidIfMatchVersion",
                    "AccessDenied",
                    "ResourceConflictException",
                    "AccessDeniedException",
                    "ResourceNotFoundException",
                    "InvalidParameterValueException",
                }
            )
            release_lock = not dispatched or rejected
            if not release_lock:
                message = (
                    "The website rollback and cache invalidation need operator verification."
                    if item.get("cache_invalidation_pending")
                    else item["execution"]["message"]
                )
                item.update(status="needs_review", summary=message)
                self.event(
                    item, "verification", "Read-only reconciliation required", item["summary"]
                )
            else:
                item.pop("execution", None)
                item.pop("cache_invalidation_pending", None)
                if not dispatched:
                    item["execution_phase"] = "cancelled"
                if isinstance(error, DomainError):
                    item.update(
                        status="expired" if error.code == "approval_expired" else "blocked",
                        block_reason=error.detail,
                        summary=error.detail,
                    )
                elif isinstance(error, ClientError):
                    item.update(
                        status="blocked",
                        summary="AWS rejected the operation before the deployment changed.",
                    )
                else:
                    item.update(
                        status="needs_review",
                        summary="Execution stopped before deployment dispatch.",
                    )
                self.event(item, "error", "Execution stopped", item["summary"])
        if release_lock:
            try:
                self.save_and_unlock(item)
            except DomainError:
                if dispatched or self.load(incident_id).get("execution_phase") != "cancelled":
                    raise
        else:
            self.save(item)
