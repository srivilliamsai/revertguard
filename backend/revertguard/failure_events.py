"""Strict AWS failure-signal validation. Signals investigate; they never approve."""

import hashlib
import json
from dataclasses import dataclass
from datetime import UTC, datetime

from .models import DomainError


@dataclass(frozen=True)
class FailureBinding:
    target_id: str
    owner: str
    account_id: str
    region: str
    source_arns: tuple[str, ...]


@dataclass(frozen=True)
class FailureSignal:
    receipt_key: str
    event_id: str
    description: str


def validate_failure_event(event, binding, now):
    def denied():
        raise DomainError(
            400,
            "failure_signal_denied",
            "The failure signal does not match an approved project source.",
        )

    try:
        if (
            len(json.dumps(event)) > 32000
            or not isinstance(event.get("id"), str)
            or not 1 <= len(event["id"]) <= 128
        ):
            denied()
        timestamp = datetime.fromisoformat(event["time"].replace("Z", "+00:00"))
        if timestamp.tzinfo is None or not -30 <= now - timestamp.timestamp() <= 900:
            denied()
        resources = event["resources"]
        if (
            event["account"] != binding.account_id
            or event["region"] != binding.region
            or len(resources) != 1
            or resources[0] not in binding.source_arns
        ):
            denied()
        source_arn = resources[0]
        detail = event["detail"]
        if (
            event["source"] == "aws.cloudwatch"
            and event["detail-type"] == "CloudWatch Alarm State Change"
        ):
            if (
                source_arn
                != (
                    f"arn:aws:cloudwatch:{binding.region}:{binding.account_id}:"
                    f"alarm:{detail['alarmName']}"
                )
                or detail["state"]["value"] != "ALARM"
                or detail.get("previousState", {}).get("value") == "ALARM"
            ):
                denied()
            change = detail["state"]["timestamp"]
            state_time = datetime.fromisoformat(change.replace("Z", "+00:00"))
            if (
                state_time.tzinfo is None
                or abs(state_time.timestamp() - timestamp.timestamp()) > 60
            ):
                denied()
            change = state_time.astimezone(UTC).isoformat()
            description = (
                "A configured CloudWatch alarm entered ALARM. Investigate deployment "
                f"and application health for {binding.target_id}. "
                "Leave a healthy running release unchanged."
            )
        elif (
            event["source"] == "aws.codepipeline"
            and event["detail-type"] == "CodePipeline Pipeline Execution State Change"
        ):
            change = detail["execution-id"]
            if (
                source_arn
                != (
                    f"arn:aws:codepipeline:{binding.region}:"
                    f"{binding.account_id}:{detail['pipeline']}"
                )
                or detail["state"] != "FAILED"
                or not isinstance(change, str)
                or not 1 <= len(change) <= 128
            ):
                denied()
            description = (
                f"A configured CodePipeline execution failed. Investigate {binding.target_id}. "
                "A build failure before deployment does not justify rolling back a "
                "healthy running release."
            )
        else:
            denied()
        receipt_key = "SIGNAL#" + hashlib.sha256(f"{source_arn}\0{change}".encode()).hexdigest()
        return FailureSignal(receipt_key, event["id"], description)
    except KeyError, TypeError, ValueError, AttributeError:
        denied()


def ingest_failure(event, binding, service):
    """Quota, receipt, incident and outbox commit together in the storage adapter."""
    from .project_api import ProjectIncidentCreate

    signal = validate_failure_event(event, binding, service.clock())
    receipt = (signal.receipt_key, {"event_id": signal.event_id, "source": "aws_failure_signal"})
    return service.create_incident(
        ProjectIncidentCreate(target_id=binding.target_id, description=signal.description),
        binding.owner,
        receipt=receipt,
    )
