"""Lambda entry points. Clients are initialized lazily, never during local imports."""

import json
import os
from functools import lru_cache
from time import time

import boto3
from botocore.config import Config
from mangum import Mangum

from .api import create_cloud_app
from .config import CloudSettings, TargetSettings
from .guardrails import Guardrails
from .harness import GATEWAY_TOOL_NAMES, HarnessInvestigator
from .hooks import evaluate_hook
from .service import CloudRecoveryService
from .store import DynamoStore
from .target import AWSTarget


def client(service):
    # Bounded retries for reads; mutations use a dedicated client with no SDK retries.
    return boto3.client(
        service,
        region_name="us-east-1",
        config=Config(
            connect_timeout=3,
            read_timeout=100 if service == "bedrock-agentcore" else 10,
            retries={"total_max_attempts": 1},
            tcp_keepalive=True,
        ),
    )


def target(settings):
    return AWSTarget(settings, client("lambda"), client("logs"), client("s3"))


@lru_cache
def service():
    settings = CloudSettings.from_env()
    return CloudRecoveryService(
        settings,
        DynamoStore(settings.table_name, client("dynamodb")),
        target(settings),
        Guardrails(client("bedrock-runtime"), settings.guardrail_id, settings.guardrail_version),
        HarnessInvestigator(client("bedrock-agentcore"), settings.harness_arn),
        request_guardrails=Guardrails(
            client("bedrock-runtime"),
            settings.request_guardrail_id,
            settings.request_guardrail_version,
        ),
    )


def registration_status():
    if os.environ.get("PUBLIC_REGISTRATION") != "open":
        return "closed"
    row = client("dynamodb").get_item(
        TableName=os.environ["REGISTRATION_TABLE"],
        Key={"pk": {"S": "SIGNUPS#" + os.environ["REVERTGUARD_USER_POOL_ID"]}},
        ProjectionExpression="#used",
        ExpressionAttributeNames={"#used": "used"},
        ConsistentRead=True,
    )
    return "full" if int(row.get("Item", {}).get("used", {"N": "0"})["N"]) >= 5 else "open"


@lru_cache
def application():
    factory = project_factory()
    return Mangum(
        create_cloud_app(
            service().settings,
            service=service(),
            projects=factory.projects,
            recovery_factory=factory,
            registration_status=registration_status,
        ),
        lifespan="off",
    )


@lru_cache
def project_factory():
    from .connections import CloudProjectFactory

    return CloudProjectFactory(CloudSettings.from_env(), client)


def api_handler(event, context):
    return application()(event, context)


def process_batch(event, expected_kind, callback, project_callback=None):
    failures = []
    for record in event.get("Records", []):
        try:
            message = json.loads(record["body"])
            if message["kind"] != expected_kind:
                raise ValueError("Unexpected job kind")
            if message.get("project_key"):
                if not project_callback:
                    raise ValueError("Unconfigured project worker")
                project_callback(message["project_key"], message["incident_id"])
            else:
                callback(message["incident_id"])
        except Exception:
            failures.append({"itemIdentifier": record["messageId"]})
    return {"batchItemFailures": failures}


def investigation_handler(event, _context):
    def investigate_project(key, incident_id):
        factory = project_factory()
        factory(factory.by_key(key)).investigate(incident_id)

    return process_batch(event, "investigate", service().investigate, investigate_project)


def executor_handler(event, _context):
    def execute_project(key, incident_id):
        factory = project_factory()
        factory(factory.by_key(key)).execute(incident_id)

    return process_batch(event, "execute", service().execute, execute_project)


def recovery_lock_monitor_handler(_event, _context):
    store = DynamoStore(os.environ["REVERTGUARD_TABLE_NAME"], client("dynamodb"))
    now = time()
    stale = []
    for key in json.loads(os.environ["REVERTGUARD_RECOVERY_LOCK_KEYS"]):
        lock = store.get(key)
        if lock and lock.get("incident_id") and lock.get("lease_until", 0) <= now:
            stale.append(key)
    print(json.dumps({"stale_recovery_locks": len(stale), "lock_keys": stale}))


def dispatcher_handler(event, _context):
    sqs = client("sqs")
    failures = []
    for record in event.get("Records", []):
        if record.get("eventName") != "INSERT":
            continue
        try:
            image = record["dynamodb"]["NewImage"]
            pk = image["pk"]["S"]
            if not (pk.startswith("JOB#") or (pk.startswith("PROJECTDATA#") and "#JOB#" in pk)):
                continue
            job = json.loads(image["record"]["S"])
            if job["kind"] not in {"investigate", "execute"}:
                raise ValueError("Unknown outbox job")
            queue = os.environ[f"REVERTGUARD_{job['kind'].upper()}_QUEUE"]
            sqs.send_message(QueueUrl=queue, MessageBody=json.dumps(job))
        except Exception:
            failures.append({"itemIdentifier": record["dynamodb"]["SequenceNumber"]})
    return {"batchItemFailures": failures}


def hook_handler(event, _context):
    guardrails = Guardrails(
        client("bedrock-runtime"),
        os.environ["REVERTGUARD_GUARDRAIL_ID"],
        os.environ["REVERTGUARD_GUARDRAIL_VERSION"],
    )
    return evaluate_hook(event, guardrails, os.environ.get("REVERTGUARD_TARGET_ID", "checkout-dev"))


def tools_handler(event, context):
    name = context.client_context.custom.get("bedrockAgentCoreToolName")
    target_id = os.environ.get("REVERTGUARD_TARGET_ID", "checkout-dev")
    if name not in GATEWAY_TOOL_NAMES or event != {"target_id": target_id}:
        raise ValueError("Only scoped development read tools are allowed")
    if os.environ.get("REVERTGUARD_PROJECT_KEY"):
        factory = read_project_factory()
        project = factory.by_key(os.environ["REVERTGUARD_PROJECT_KEY"])
        if project.id != target_id:
            raise ValueError("Native read-tool project binding changed")
        aws_target = factory.adapter(project)
    else:
        aws_target = target(TargetSettings.from_env())
    snapshot = aws_target.snapshot()
    if name == "reads___get_deployment":
        return {"evidence_id": "deployment", "deployment": snapshot.model_dump()}
    evidence_id = "errors" if name == "reads___get_recent_errors" else "runbook"
    return next(e.model_dump() for e in aws_target.evidence(snapshot) if e.id == evidence_id)


def read_project_factory():
    from types import SimpleNamespace

    from .connections import CloudProjectFactory

    settings = SimpleNamespace(
        account_id=os.environ["REVERTGUARD_ACCOUNT_ID"],
        region="us-east-1",
        table_name=os.environ["REVERTGUARD_TABLE_NAME"],
    )
    return CloudProjectFactory(
        settings, client, json.loads(os.environ["REVERTGUARD_TOOL_BINDINGS"]), read_only=True
    )


def deployment_guard_handler(event, _context):
    from ..models import DomainError
    from .deployment_guard import DeploymentGuard
    from .project_store import ProjectRecoveryStore

    factory = read_project_factory()
    project = factory.by_key(os.environ["REVERTGUARD_PROJECT_KEY"])
    if (
        project.connection.kind not in {"ecs", "codedeploy"}
        or not isinstance(event, dict)
        or set(event) - {"action", "run_id", "expected_version"}
    ):
        raise DomainError(400, "guard_request", "Invalid deployment guard request.")
    guard = DeploymentGuard(ProjectRecoveryStore(factory.base, project), project)
    if event.get("action") == "acquire":
        return guard.acquire(event.get("run_id", ""))
    if event.get("action") == "release" and isinstance(event.get("expected_version"), str):
        return guard.release(
            event.get("run_id", ""), event["expected_version"], factory.adapter(project)
        )
    raise DomainError(400, "guard_request", "Choose acquire or release with the expected version.")


def failure_event_handler(event, _context):
    from ..failure_events import FailureBinding, ingest_failure
    from ..models import DomainError
    from ..projects import event_source_arn

    key = os.environ.get("REVERTGUARD_PROJECT_KEY")
    if key:
        factory = project_factory()
        try:
            project = factory.by_key(key)
        except DomainError as error:
            if error.code == "connection_inactive":
                return {"ignored": True, "reason": "connection_inactive"}
            raise
        binding = FailureBinding(
            project.id,
            project.owner,
            project.account_id,
            project.region,
            tuple(event_source_arn(project, row) for row in project.event_sources),
        )
        recovery = factory(project)
    else:
        owner = os.environ.get("REVERTGUARD_FAILURE_OWNER", "")
        if not owner or owner == "DISABLED":
            return {"ignored": True, "reason": "automatic_investigation_disabled"}
        recovery = service()
        binding = FailureBinding(
            "checkout-dev",
            owner,
            recovery.settings.account_id,
            recovery.settings.region,
            tuple(json.loads(os.environ.get("REVERTGUARD_FAILURE_SOURCES", "[]"))),
        )
    try:
        incident = ingest_failure(event, binding, recovery)
    except DomainError as error:
        if error.code == "recovery_paused":
            return {"ignored": True, "reason": "recovery_paused"}
        raise
    return {"incident_id": incident.id, "status": incident.status, "approval_required": True}
