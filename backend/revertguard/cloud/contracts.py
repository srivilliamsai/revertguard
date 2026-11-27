import hashlib
import json
import secrets

from ..investigator import RUNBOOK_VERSION
from ..models import DomainError, Proposal


def proposal_hash(data) -> str:
    if isinstance(data, Proposal):
        data = data.model_dump(exclude={"action_hash"})
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


def validate_proposal(proposal, settings, owner, now, deployment):
    if proposal.expires_at <= now:
        raise DomainError(410, "approval_expired", "Approval expired. Investigate again.")
    if (
        proposal.owner != owner
        or proposal.target_id != getattr(settings, "target_id", "checkout-dev")
        or proposal.function_name != settings.function_name
        or proposal.alias != settings.alias
        or proposal.region != settings.region
        or proposal.target_version != settings.healthy_version
        or not secrets.compare_digest(proposal.action_hash, proposal_hash(proposal))
        or proposal.expected_version != deployment.current_version
        or proposal.expected_revision != deployment.revision
        or deployment.current_version == settings.healthy_version
        or deployment.health != "failing"
        or proposal.runbook_version
        != ("connected-recovery/1.0" if hasattr(settings, "project_key") else RUNBOOK_VERSION)
        or set(proposal.evidence_ids) != {"deployment", "errors", "runbook"}
    ):
        raise DomainError(
            409, "stale_deployment", "The approved action no longer matches the deployment."
        )
