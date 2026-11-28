import hashlib
import json
import time

from ..investigator import RUNBOOK, RUNBOOK_VERSION, redact
from ..models import Deployment, DomainError, Evidence


class AWSTarget:
    def __init__(self, settings, lambda_client, logs_client, s3_client):
        self.settings = settings
        self.lambda_client = lambda_client
        self.logs = logs_client
        self.s3 = s3_client

    def alias(self):
        alias = self.lambda_client.get_alias(
            FunctionName=self.settings.function_name, Name=self.settings.alias
        )
        if alias.get("RoutingConfig", {}).get("AdditionalVersionWeights"):
            raise DomainError(409, "weighted_alias", "Weighted deployments require manual review.")
        return alias

    def checks(self, qualifier):
        checks = []
        for name in ("checkout", "pricing", "contract"):
            response = self.lambda_client.invoke(
                FunctionName=self.settings.function_name,
                Qualifier=qualifier,
                InvocationType="RequestResponse",
                Payload=json.dumps({"check": name}).encode(),
            )
            stream = response["Payload"]
            try:
                raw = stream.read(16001)
            finally:
                stream.close()
            if len(raw) > 16000:
                raise ValueError("Health response exceeded limit")
            body = json.loads(raw)
            expected = {
                "checkout": {"subtotal": 3998, "currency": "USD"},
                "pricing": {"unit_price": 1999, "currency": "USD"},
                "contract": {"schema": "checkout/1", "currency": "USD"},
            }[name]
            passed = (
                not response.get("FunctionError")
                and body.get("statusCode") == 200
                and body.get("check") == name
                and body.get("healthy") is True
                and all(body.get(key) == value for key, value in expected.items())
                and str(response.get("ExecutedVersion")) == str(body.get("version"))
                and (not qualifier.isdigit() or response.get("ExecutedVersion") == qualifier)
            )
            checks.append(
                {
                    "name": name,
                    "passed": passed,
                    "version": str(response.get("ExecutedVersion", "unknown")),
                }
            )
        return checks

    def snapshot(self):
        alias = self.alias()
        checks = self.checks(self.settings.alias)
        stable = self.alias()
        if stable["RevisionId"] != alias["RevisionId"]:
            raise DomainError(409, "stale_deployment", "Deployment changed while checking health.")
        if any(check["version"] != alias["FunctionVersion"] for check in checks):
            raise DomainError(409, "mixed_versions", "Health checks observed a different version.")
        return Deployment(
            function_name=self.settings.function_name,
            region=self.settings.region,
            alias=self.settings.alias,
            current_version=alias["FunctionVersion"],
            healthy_version=self.settings.healthy_version,
            revision=alias["RevisionId"],
            health="healthy" if all(c["passed"] for c in checks) else "failing",
        )

    def evidence(self, snapshot):
        response = self.logs.filter_log_events(
            logGroupName=f"/aws/lambda/{self.settings.function_name}",
            startTime=int((time.time() - 900) * 1000),
            filterPattern='"ERROR"',
            limit=50,
        )
        messages = "\n".join(event["message"][:500] for event in response.get("events", []))[:12000]
        obj = self.s3.get_object(Bucket=self.settings.runbook_bucket, Key=self.settings.runbook_key)
        body = obj["Body"]
        try:
            runbook = body.read(16001).decode()
        finally:
            body.close()
        if hashlib.sha256(runbook.encode()).digest() != hashlib.sha256(RUNBOOK.encode()).digest():
            raise ValueError("Runbook digest does not match the approved procedure")
        return [
            Evidence(
                id="deployment",
                title="Deployment snapshot",
                source="AWS Lambda GetAlias",
                content=snapshot.model_dump_json(),
            ),
            Evidence(
                id="errors",
                title="Recent application logs",
                source="CloudWatch · 15 min",
                content=redact(messages)
                or "No recent errors returned within the bounded log window.",
            ),
            Evidence(
                id="runbook",
                title="Approved rollback procedure",
                source=RUNBOOK_VERSION,
                content=runbook,
            ),
        ]

    def rollback(self, proposal, *, before_dispatch=lambda: None):
        # The injected mutation client has SDK retries disabled: unknown writes are reconciled.
        before_dispatch()
        return self.lambda_client.update_alias(
            FunctionName=self.settings.function_name,
            Name=self.settings.alias,
            FunctionVersion=proposal.target_version,
            RevisionId=proposal.expected_revision,
        )
