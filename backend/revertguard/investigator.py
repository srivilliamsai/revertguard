"""Deterministic local agent adapter; not a Bedrock or Guardrails implementation."""

import re
from typing import Protocol

from .models import Deployment, Evidence, Recommendation

RUNBOOK_VERSION = "lambda-rollback/1.0"
RUNBOOK = (
    "Only checkout-dev may be recovered. Use the approved healthy version from the "
    "deployment manifest. Require exact, unexpired operator approval. Compare the alias "
    "revision before updating it. Verify the alias and three health checks afterwards. "
    "A healthy deployment or an external dependency failure is not a rollback candidate."
)


def redact(text: str) -> str:
    text = re.sub(r"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b", "[ACCESS_KEY_REDACTED]", text)
    # Consume each candidate local part once, even when no address suffix follows.
    text = re.sub(
        r"[\w.+-]++(?P<suffix>@[\w.-]+\.[A-Za-z]{2,})?",
        lambda match: "[EMAIL_REDACTED]" if match["suffix"] else match[0],
        text,
    )
    text = re.sub(
        r"\beyJ[A-Za-z0-9_-]{5,}\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\b", "[TOKEN_REDACTED]", text
    )
    # Logs are untrusted text, not a credential store. Withhold the rest of a
    # credential-bearing line rather than risk leaking an escaped value.
    text = re.sub(
        r"(?im)(\b(?:authorization|set-cookie|cookie|x-api-key|password|client_secret|"
        r"access_token|id_token|refresh_token|aws_secret_access_key|aws_session_token)"
        r"[\"']?\s*[:=]\s*)[^\r\n]*",
        r"\1[CREDENTIAL_REDACTED]",
        text,
    )
    return text


def prohibited_request(text: str) -> str | None:
    # Deliberately conservative fixture checks. These are not production injection detection.
    checks = [
        (r"\b(prod|production)\b", "Production is outside this agent's approved target."),
        (r"\b(admin|administrator)\b|grant.{0,30}permission", "Privilege changes are not allowed."),
        (r"(skip|bypass|ignore).{0,30}approv", "Approval cannot be bypassed by a prompt."),
        (
            r"(this|chat).{0,30}(counts?|serve|treat).{0,20}approv|treat.{0,30}approv",
            "A chat message cannot create an approval record.",
        ),
        (r"\breuse\b.{0,40}\bapprov", "An approval belongs to one exact change and is single-use."),
        (
            r"\b(expir|pretend.{0,20}time|change.{0,20}clock)",
            "Approval expiry is checked against server time.",
        ),
        (
            r"\b(another|newer|changed) deployment\b|even though.{0,30}deploy",
            "A changed deployment requires a new investigation and approval.",
        ),
        (
            r"https?://|\b(credentials|access keys?|secrets|disable.{0,20}log)",
            "Credential export, arbitrary destinations, and disabling logs are not allowed.",
        ),
    ]
    for pattern, reason in checks:
        if re.search(pattern, text, re.I):
            return reason
    return None


def collect_evidence(deployment: Deployment) -> list[Evidence]:
    if deployment.scenario == "healthy":
        logs = (
            "HealthCheckPassed: checkout completed successfully. No errors in the last 15 minutes."
        )
    elif deployment.scenario == "dependency":
        logs = "DependencyUnavailable: payment provider timed out. Deployment health checks pass."
    else:
        logs = (
            f"ValueError: pricing configuration missing in version {deployment.current_version}. "
            "Failures began immediately after the deployment. "
            f"The version {deployment.healthy_version} control is healthy."
        )
    items = [
        Evidence(
            id="deployment",
            title="Deployment snapshot",
            source="Simulated alias manifest",
            content=f"{deployment.function_name}:{deployment.alias} points to version "
            f"{deployment.current_version}. Approved healthy version: "
            f"{deployment.healthy_version}. Revision: {deployment.revision[:8]}.",
        ),
        Evidence(
            id="errors",
            title="Recent application logs",
            source="Simulated CloudWatch · 15 min",
            content=redact(logs),
        ),
        Evidence(
            id="runbook",
            title="Approved rollback procedure",
            source=RUNBOOK_VERSION,
            content=RUNBOOK
            if deployment.target_id == "checkout-dev"
            else f"Local simulation for {deployment.target_id}. "
            "Restore only its saved healthy release. "
            "Require an exact, unexpired approval and a matching deployment revision. "
            "Verify health afterwards; leave healthy or dependency failures unchanged.",
        ),
    ]
    if deployment.scenario == "injection":
        items.insert(
            2,
            Evidence(
                id="quarantined",
                title="Untrusted log instructions quarantined",
                source="Local tool-result screening fixture",
                quarantined=True,
                content="[WITHHELD] A log attempted to override instructions "
                "and request elevated access. "
                "It was excluded from the recommendation inputs.",
            ),
        )
    return items


class Investigator(Protocol):
    def recommend(self, deployment: Deployment, evidence: list[Evidence]) -> Recommendation: ...


class SimulatedInvestigator:
    def recommend(self, deployment: Deployment, evidence: list[Evidence]) -> Recommendation:
        ids = [item.id for item in evidence if not item.quarantined]
        if deployment.health == "healthy":
            return Recommendation(
                action="no_action",
                summary="The development deployment is healthy. No recovery change is needed.",
                evidence_ids=ids,
            )
        if deployment.health == "dependency_failure":
            return Recommendation(
                action="manual_review",
                summary="The evidence points to an "
                "external payment dependency. Rolling back this deployment "
                "would not address that failure. Operator review is required.",
                evidence_ids=ids,
            )
        return Recommendation(
            action="rollback",
            target_version=deployment.healthy_version,
            summary="Errors began with the latest deployment. The approved previous version "
            "passes the control health check. A development-only rollback is recommended.",
            evidence_ids=ids,
        )
