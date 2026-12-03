"""Version-bound provider connectors. Clients are injected and writes are never retried."""

import copy
import hashlib
import http.client
import json
import re
from contextlib import closing
from urllib.parse import quote

from .health import matches_expected, probe_https
from .investigator import redact
from .models import Deployment, DomainError, Evidence


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, default=str).encode()).hexdigest()


def validate_release(project, release):
    try:
        _validate_release(project, release)
    except (TypeError, ValueError, AttributeError, KeyError) as error:
        raise DomainError(
            422, "invalid_release", "Release artifact details are invalid."
        ) from error


def bundle_version(location):
    return (
        f"s3://{location.get('bucket')}/{location.get('key')}?versionId="
        f"{quote(str(location.get('version')), safe='')}"
    )


def _validate_release(project, release):
    connection = project.connection
    prefix = f"arn:aws:ecs:{project.region}:{project.account_id}:task-definition/"
    match connection.kind:
        case "lambda":
            valid = re.fullmatch(r"[1-9]\d*", release.version) and not release.artifact
        case "ecs":
            valid = re.fullmatch(
                re.escape(prefix) + r"[A-Za-z0-9_-]+:[1-9]\d*", release.version
            ) and set(release.artifact) == {"health_version", "task_role_arn", "execution_role_arn"}
            valid = valid and all(
                value is None
                or (
                    isinstance(value, str)
                    and re.fullmatch(
                        f"arn:aws:iam::{project.account_id}:role/[A-Za-z0-9_+=,.@/-]+", value
                    )
                )
                for key, value in release.artifact.items()
                if key.endswith("role_arn")
            )
        case "cloudfront":
            valid = (
                release.version.startswith("/" + connection.release_prefix)
                and re.fullmatch(r"/releases/[A-Za-z0-9/_-]+", release.version)
                and set(release.artifact) == {"health_version", "manifest_version", "sha256"}
                and re.fullmatch(r"[a-f0-9]{64}", release.artifact.get("sha256", ""))
                and release.artifact.get("manifest_version") not in (None, "", "null")
            )
        case "codedeploy":
            location = release.artifact.get("s3_location", {})
            valid = (
                set(release.artifact) == {"health_version", "s3_location"}
                and set(location) == {"bucket", "key", "version", "bundleType", "eTag"}
                and re.fullmatch(r"[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]", location.get("bucket", ""))
                and re.fullmatch(r"releases/[A-Za-z0-9/_.-]+", location.get("key", ""))
                and ".." not in location.get("key", "")
                and location.get("version") not in (None, "", "null")
                and location.get("bundleType") in {"zip", "tar", "tgz"}
                and re.fullmatch(r"[A-Fa-f0-9-]{16,80}", location.get("eTag", ""))
                and release.version == bundle_version(location)
            )
        case _:
            valid = False
    if not valid:
        raise DomainError(
            422,
            "invalid_release",
            (
                "Use an immutable release identifier and the artifact fields "
                "required by this connection."
            ),
        )
    if connection.kind != "lambda" and (
        not isinstance(release.artifact.get("health_version"), str)
        or not 1 <= len(release.artifact["health_version"]) <= 100
    ):
        raise DomainError(
            422,
            "health_version_required",
            "A release needs the version value returned by its HTTPS health checks.",
        )


def runbook(project):
    return (
        f"Approved development recovery procedure for {project.connection.kind}. "
        "Read the deployment snapshot, bounded application errors and this procedure. "
        "Recommend restoring only the registered, verified healthy release when the running "
        "release is unhealthy. Leave an already healthy deployment unchanged. A failed build "
        "that did not change the running release needs investigation rather than rollback. "
        "Return manual_review for an unfamiliar release, external dependency failure, "
        "concurrent deployment, or uncertain evidence. The authenticated controller requires "
        "a fresh exact operator approval, project revision, deployment revision and expiry."
    )


class ProjectTarget:
    def __init__(
        self, project, healthy, releases, clients, *, http_probe=probe_https, coordinator=None
    ):
        self.project = project
        self.healthy = healthy
        self.releases = {release.version: release for release in releases}
        self.clients = clients
        self.http_probe = http_probe
        self.coordinator = coordinator
        for release in releases:
            validate_release(project, release)

    @property
    def connection(self):
        return self.project.connection

    def snapshot(self):
        before = self.alias()
        if self.connection.kind == "lambda":
            checks = self.lambda_checks(self.alias_name)
        else:
            checks = self.http_checks(before, before["FunctionVersion"])
        after = self.alias()
        if before["RevisionId"] != after["RevisionId"]:
            raise DomainError(409, "stale_deployment", "Deployment changed while checking health.")
        health = "unknown"
        if checks:
            healthy = all(c["passed"] and c["version"] == before["FunctionVersion"] for c in checks)
            health = "healthy" if healthy else "failing"
        return Deployment(
            target_id=self.project.id,
            name=self.project.name,
            function_name=self.resource_name,
            alias=self.alias_name,
            region=self.project.region,
            environment=self.project.environment,
            current_version=before["FunctionVersion"],
            healthy_version=self.healthy.version,
            revision=before["RevisionId"],
            health=health,
        )

    def checks(self, qualifier):
        if self.connection.kind == "lambda":
            return self.lambda_checks(qualifier)
        state = self.alias()
        if qualifier == self.alias_name:
            qualifier = state["FunctionVersion"]
        return self.http_checks(state, qualifier)

    def http_checks(self, state, qualifier):
        release = self.releases.get(qualifier)
        if not release or state["FunctionVersion"] != qualifier or not state.get("DeploymentReady"):
            return []
        checks = []
        for check in self.project.health_checks:
            try:
                passed = self.http_probe(check, release.artifact["health_version"])
            except OSError, ValueError, TypeError, http.client.HTTPException:
                passed = False
            checks.append(
                {"name": check.name, "passed": bool(passed), "version": state["FunctionVersion"]}
            )
        return checks

    def control_checks(self):
        """Inactive HTTP releases use prior real verification plus immutable artifacts.

        They are not represented as fresh HTTP tests of a non-running release.
        The executor performs fresh version-bound checks after dispatch.
        """
        if self.connection.kind == "lambda":
            return self.checks(self.healthy.version)
        recorded = self.healthy.checks
        if (
            self.healthy.verification != "healthy"
            or not self.healthy.verified_at
            or {row.get("name") for row in recorded}
            != {row.name for row in self.project.health_checks}
            or len(recorded) != len(self.project.health_checks)
            or not all(
                row.get("passed") and row.get("version") == self.healthy.version for row in recorded
            )
        ):
            raise DomainError(
                409,
                "baseline_unverified",
                "The healthy release needs verification while it is serving traffic.",
            )
        self.verify_artifact(self.healthy)
        return recorded

    def verify_artifact(self, release):
        if self.connection.kind == "ecs":
            task = self.clients["ecs"].describe_task_definition(taskDefinition=release.version)[
                "taskDefinition"
            ]
            if (
                task.get("taskDefinitionArn") != release.version
                or task.get("status") != "ACTIVE"
                or not task.get("containerDefinitions")
                or task.get("taskRoleArn") != release.artifact["task_role_arn"]
                or task.get("executionRoleArn") != release.artifact["execution_role_arn"]
                or any(
                    not re.search(r"@sha256:[a-f0-9]{64}$", row.get("image", ""))
                    for row in task["containerDefinitions"]
                )
            ):
                raise DomainError(
                    409,
                    "artifact_unpinned",
                    "ECS recovery requires active task definitions with images pinned by digest.",
                )
        elif self.connection.kind == "codedeploy":
            location = release.artifact["s3_location"]
            head = self.clients["s3"].head_object(
                Bucket=location["bucket"],
                Key=location["key"],
                VersionId=location["version"],
                ExpectedBucketOwner=self.project.account_id,
            )
            if (
                head.get("VersionId") != location["version"]
                or head.get("ETag", "").strip('"') != location["eTag"]
            ):
                raise DomainError(
                    409, "artifact_changed", "The versioned deployment bundle changed."
                )

    def lambda_checks(self, qualifier):
        checks = []
        for check in self.project.health_checks:
            result = self.clients["lambda"].invoke(
                FunctionName=self.connection.function_name,
                Qualifier=qualifier,
                InvocationType="RequestResponse",
                Payload=json.dumps(check.payload).encode(),
            )
            version = result.get("ExecutedVersion", "unknown")
            payload = result["Payload"]
            try:
                data = payload.read(16001)
                body = json.loads(data) if len(data) <= 16000 else None
                passed = (
                    isinstance(body, dict)
                    and not result.get("FunctionError")
                    and matches_expected(body, check.expected)
                    and (not qualifier.isdigit() or version == qualifier)
                    and ("version" not in body or str(body["version"]) == version)
                )
            except ValueError, TypeError, OSError, http.client.HTTPException:
                passed = False
            finally:
                payload.close()
            checks.append({"name": check.name, "passed": bool(passed), "version": version})
        return checks

    def evidence(self, snapshot):
        response = self.clients["logs"].filter_log_events(
            logGroupName=self.project.log_group, startTime=self.log_start(), limit=50
        )
        text = "\n".join(row["message"][:500] for row in response.get("events", []))[:12000]
        return [
            Evidence(
                id="deployment",
                title="Deployment snapshot",
                source=self.connection.kind,
                content=snapshot.model_dump_json(),
            ),
            Evidence(
                id="errors",
                title="Recent application logs",
                source="CloudWatch · 15 min",
                content=redact(text) or "No errors returned in the bounded log window.",
            ),
            Evidence(
                id="runbook",
                title="Approved recovery procedure",
                source="connected-recovery/1.0",
                content=runbook(self.project),
            ),
        ]

    @staticmethod
    def log_start():
        import time

        return int((time.time() - 900) * 1000)

    def precondition(self, proposal):
        if (
            proposal.owner != self.project.owner
            or proposal.target_id != self.project.id
            or proposal.function_name != self.resource_name
            or proposal.alias != self.alias_name
            or proposal.region != self.project.region
            or proposal.target_version != self.healthy.version
        ):
            raise DomainError(
                409, "target_changed", "The approved recovery no longer matches this project."
            )
        state = self.alias()
        if (
            state["RevisionId"] != proposal.expected_revision
            or state["FunctionVersion"] != proposal.expected_version
        ):
            raise DomainError(409, "stale_deployment", "Deployment changed after approval.")
        if self.connection.kind in {"ecs", "codedeploy"}:
            if not state.get("DeploymentReady"):
                raise DomainError(
                    409, "deployment_in_progress", "An unsettled deployment requires manual review."
                )
            if not self.coordinator:
                raise DomainError(
                    409,
                    "coordination_required",
                    "This deployment requires the project deployment guard.",
                )
            self.coordinator.assert_recovery_lock(self.project.key, proposal)
        return state


class LambdaTarget(ProjectTarget):
    @property
    def resource_name(self):
        return self.connection.function_name

    @property
    def alias_name(self):
        return self.connection.alias

    def alias(self):
        result = self.clients["lambda"].get_alias(
            FunctionName=self.connection.function_name, Name=self.connection.alias
        )
        if result.get("RoutingConfig", {}).get("AdditionalVersionWeights"):
            raise DomainError(409, "weighted_alias", "Weighted aliases require manual review.")
        return result

    def rollback(self, proposal, *, before_dispatch=lambda: None):
        self.precondition(proposal)
        before_dispatch()
        return self.clients["lambda"].update_alias(
            FunctionName=self.connection.function_name,
            Name=self.connection.alias,
            FunctionVersion=proposal.target_version,
            RevisionId=proposal.expected_revision,
        )


class ECSTarget(ProjectTarget):
    @property
    def resource_name(self):
        return (
            f"arn:aws:ecs:{self.project.region}:{self.project.account_id}:"
            f"service/{self.connection.cluster}/{self.connection.service}"
        )

    alias_name = "service"

    def alias(self):
        response = self.clients["ecs"].describe_services(
            cluster=self.connection.cluster, services=[self.connection.service]
        )
        services = response.get("services", [])
        if (
            response.get("failures")
            or len(services) != 1
            or services[0]["serviceArn"] != self.resource_name
        ):
            raise DomainError(
                409, "target_unavailable", "The registered ECS service is unavailable."
            )
        service = services[0]
        if service.get("deploymentController", {}).get("type", "ECS") != "ECS":
            raise DomainError(
                409,
                "deployment_controller",
                "This connector requires the ECS deployment controller.",
            )
        deployments = service.get("deployments", [])
        ready = (
            len(deployments) == 1
            and deployments[0].get("rolloutState") == "COMPLETED"
            and service.get("runningCount") == service.get("desiredCount")
            and service.get("pendingCount") == 0
        )
        revision = digest(
            {
                key: service.get(key)
                for key in (
                    "taskDefinition",
                    "deployments",
                    "desiredCount",
                    "runningCount",
                    "pendingCount",
                    "deploymentController",
                )
            }
        )
        return {
            "FunctionVersion": service["taskDefinition"],
            "RevisionId": revision,
            "DeploymentReady": ready,
        }

    def rollback(self, proposal, *, before_dispatch=lambda: None):
        self.precondition(proposal)
        before_dispatch()
        result = self.clients["ecs"].update_service(
            cluster=self.connection.cluster,
            service=self.connection.service,
            taskDefinition=proposal.target_version,
        )["service"]
        return {
            "FunctionVersion": result["taskDefinition"],
            "RevisionId": self.alias()["RevisionId"],
        }


class CodeDeployTarget(ProjectTarget):
    @property
    def resource_name(self):
        return f"{self.connection.application}/{self.connection.deployment_group}"

    alias_name = "deployment-group"

    def alias(self):
        group = self.clients["codedeploy"].get_deployment_group(
            applicationName=self.connection.application,
            deploymentGroupName=self.connection.deployment_group,
        )["deploymentGroupInfo"]
        if (
            group.get("computePlatform") != "Server"
            or group.get("deploymentStyle", {}).get("deploymentType") != "IN_PLACE"
        ):
            raise DomainError(
                409,
                "unsupported_deployment",
                "This connector requires EC2/On-Premises in-place CodeDeploy deployments.",
            )
        deployment_id = group.get("lastAttemptedDeployment", {}).get("deploymentId")
        if not deployment_id:
            raise DomainError(
                409, "deployment_missing", "Register a previously deployed release before recovery."
            )
        info = self.clients["codedeploy"].get_deployment(deploymentId=deployment_id)[
            "deploymentInfo"
        ]
        if (
            info["applicationName"] != self.connection.application
            or info["deploymentGroupName"] != self.connection.deployment_group
        ):
            raise DomainError(409, "target_changed", "The deployment belongs to another project.")
        location = info.get("revision", {}).get("s3Location", {})
        version = bundle_version(location)
        return {
            "FunctionVersion": version,
            "RevisionId": deployment_id,
            "DeploymentReady": info["status"] == "Succeeded",
        }

    def rollback(self, proposal, *, before_dispatch=lambda: None):
        self.precondition(proposal)
        before_dispatch()
        result = self.clients["codedeploy"].create_deployment(
            applicationName=self.connection.application,
            deploymentGroupName=self.connection.deployment_group,
            revision={"revisionType": "S3", "s3Location": self.healthy.artifact["s3_location"]},
            deploymentConfigName="CodeDeployDefault.OneAtATime",
            description=f"RevertGuard approved recovery {proposal.id}",
        )
        return {"FunctionVersion": proposal.target_version, "RevisionId": result["deploymentId"]}


class StaticTarget(ProjectTarget):
    @property
    def resource_name(self):
        return (
            f"arn:aws:cloudfront::{self.project.account_id}:"
            f"distribution/{self.connection.distribution_id}"
        )

    @property
    def alias_name(self):
        return self.connection.origin_id

    def distribution(self):
        response = self.clients["cloudfront"].get_distribution(Id=self.connection.distribution_id)
        distribution = response["Distribution"]
        if (
            distribution["ARN"] != self.resource_name
            or not distribution["DistributionConfig"]["Enabled"]
        ):
            raise DomainError(
                409, "target_unavailable", "The registered website distribution is unavailable."
            )
        config = distribution["DistributionConfig"]
        origins = [
            row for row in config["Origins"]["Items"] if row["Id"] == self.connection.origin_id
        ]
        if (
            len(config["Origins"]["Items"]) != 1
            or len(origins) != 1
            or origins[0]["DomainName"]
            not in {
                f"{self.connection.bucket}.s3.{self.project.region}.amazonaws.com",
                f"{self.connection.bucket}.s3.amazonaws.com",
            }
        ):
            raise DomainError(409, "origin_changed", "The registered S3 website origin changed.")
        if config["DefaultCacheBehavior"][
            "TargetOriginId"
        ] != self.connection.origin_id or config.get("CacheBehaviors", {}).get("Quantity", 0):
            raise DomainError(
                409,
                "complex_distribution",
                "Multiple website origins or cache behaviors require manual review.",
            )
        return response, origins[0]

    def alias(self):
        response, origin = self.distribution()
        return {
            "FunctionVersion": origin.get("OriginPath", ""),
            "RevisionId": response["ETag"],
            "DeploymentReady": response["Distribution"]["Status"] == "Deployed",
        }

    def rollback(self, proposal, *, before_dispatch=lambda: None):
        self.precondition(proposal)
        self.verify_artifact(self.healthy)
        response, _ = self.distribution()
        if response["ETag"] != proposal.expected_revision:
            raise DomainError(
                409, "stale_deployment", "Website configuration changed after approval."
            )
        config = copy.deepcopy(response["Distribution"]["DistributionConfig"])
        origin = next(
            row for row in config["Origins"]["Items"] if row["Id"] == self.connection.origin_id
        )
        origin["OriginPath"] = proposal.target_version
        before_dispatch()
        result = self.clients["cloudfront"].update_distribution(
            Id=self.connection.distribution_id,
            IfMatch=proposal.expected_revision,
            DistributionConfig=config,
        )
        # OriginPath is not a viewer cache key. Invalidate old cached viewer paths.
        self.clients["cloudfront"].create_invalidation(
            DistributionId=self.connection.distribution_id,
            InvalidationBatch={
                "CallerReference": f"revertguard-{proposal.id}",
                "Paths": {"Quantity": 1, "Items": ["/*"]},
            },
        )
        return {"FunctionVersion": proposal.target_version, "RevisionId": result["ETag"]}

    def verify_artifact(self, release):
        prefix = release.version.strip("/") + "/"
        s3 = self.clients["s3"]
        bucket = {"Bucket": self.connection.bucket, "ExpectedBucketOwner": self.project.account_id}
        if s3.get_bucket_versioning(**bucket).get("Status") != "Enabled":
            raise DomainError(
                409,
                "release_unsealed",
                "Website recovery requires a versioned, sealed release prefix.",
            )
        policy = json.loads(s3.get_bucket_policy(**bucket)["Policy"])
        required = {"s3:PutObject", "s3:DeleteObject", "s3:DeleteObjectVersion"}
        denied = set()
        for statement in policy.get("Statement", []):
            resources = statement.get("Resource", [])
            resources = [resources] if isinstance(resources, str) else resources
            actions = statement.get("Action", [])
            actions = [actions] if isinstance(actions, str) else actions
            if (
                statement.get("Effect") == "Deny"
                and statement.get("Principal") in ("*", {"AWS": "*"})
                and not statement.get("Condition")
                and f"arn:aws:s3:::{self.connection.bucket}/{prefix}*" in resources
            ):
                denied.update(
                    required
                    if "s3:*" in actions or "*" in actions
                    else required.intersection(actions)
                )
        if denied != required:
            raise DomainError(
                409,
                "release_unsealed",
                (
                    "Seal the exact website release prefix against overwrites and "
                    "deletions before using it for recovery."
                ),
            )
        manifest = s3.get_object(
            **bucket,
            Key=prefix + "release.json",
            VersionId=release.artifact["manifest_version"],
        )
        with closing(manifest["Body"]) as stream:
            body = stream.read(100001)
        if len(body) > 100000 or hashlib.sha256(body).hexdigest() != release.artifact["sha256"]:
            raise DomainError(
                409, "artifact_changed", "The approved website release manifest changed."
            )
        try:
            document = json.loads(body)
        except (ValueError, UnicodeError) as error:
            raise DomainError(
                409, "invalid_manifest", "The release manifest must be JSON."
            ) from error
        files = document.get("files") if isinstance(document, dict) else None
        if (
            not isinstance(files, list)
            or not 1 <= len(files) <= 500
            or document.get("version") != release.artifact["health_version"]
            or any(not isinstance(row, dict) for row in files)
        ):
            raise DomainError(
                409,
                "invalid_manifest",
                "Website manifest must list the version and each release asset.",
            )
        files = [
            *files,
            {"path": "release.json", "version_id": release.artifact["manifest_version"]},
        ]
        paths = set()
        for asset in files:
            path = asset.get("path", "")
            version_id = asset.get("version_id")
            if (
                not isinstance(path, str)
                or not re.fullmatch(r"[A-Za-z0-9_./-]{1,1024}", path)
                or ".." in path
                or path.startswith("/")
                or path in paths
                or not isinstance(version_id, str)
                or not version_id
                or version_id == "null"
            ):
                raise DomainError(
                    409,
                    "invalid_manifest",
                    "Every website asset needs a path and pinned S3 version.",
                )
            paths.add(path)
        for asset in files:
            head = s3.head_object(**bucket, Key=prefix + asset["path"])
            if head.get("VersionId") != asset["version_id"]:
                raise DomainError(
                    409, "artifact_changed", "A website asset no longer matches its sealed version."
                )


ADAPTERS = {
    "lambda": LambdaTarget,
    "ecs": ECSTarget,
    "codedeploy": CodeDeployTarget,
    "cloudfront": StaticTarget,
}
