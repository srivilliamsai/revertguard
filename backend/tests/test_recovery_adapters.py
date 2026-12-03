import copy
import hashlib
import io
import json
from unittest.mock import Mock

import pytest
from revertguard.models import DomainError, Proposal
from revertguard.projects import Project, Release
from revertguard.recovery_adapters import ADAPTERS, validate_release

ACCOUNT = "123456789012"


def project_for(kind):
    connections = {
        "lambda": {"kind": kind, "function_name": "payments-dev", "alias": "dev"},
        "ecs": {"kind": kind, "cluster": "development", "service": "payments-dev"},
        "codedeploy": {
            "kind": kind,
            "application": "payments-dev",
            "deployment_group": "development",
        },
        "cloudfront": {
            "kind": kind,
            "distribution_id": "E1234567890ABC",
            "origin_id": "website",
            "bucket": "payments-development",
            "release_prefix": "releases/",
        },
    }
    return Project(
        id="payments-dev",
        name="Payments",
        account_id=ACCOUNT,
        connection=connections[kind],
        log_group="/development/payments",
        health_checks=[
            {
                "name": name,
                "transport": "lambda" if kind == "lambda" else "https",
                "url": None if kind == "lambda" else f"https://payments.example.com/{name}",
                "expected": {"healthy": True},
            }
            for name in ["health", "business", "contract"]
        ],
        owner="a4087408-50d1-70d7-9e03-1f0c90f9fcce",
        revision=2,
        created_at="2026-11-26T00:00:00+00:00",
        updated_at="2026-11-26T00:00:00+00:00",
        mode="cloud",
        status="active",
    )


def release_for(project, number="8"):
    kind = project.connection.kind
    versions = {
        "lambda": number,
        "ecs": f"arn:aws:ecs:us-east-1:{ACCOUNT}:task-definition/payments:{number}",
        "codedeploy": f"s3://payments-artifacts/releases/app.zip?versionId=version{number}",
        "cloudfront": f"/releases/v{number}",
    }
    artifacts = {
        "lambda": {},
        "ecs": {"health_version": f"v{number}", "task_role_arn": None, "execution_role_arn": None},
        "codedeploy": {
            "health_version": f"v{number}",
            "s3_location": {
                "bucket": "payments-artifacts",
                "key": "releases/app.zip",
                "version": f"version{number}",
                "bundleType": "zip",
                "eTag": "a" * 32,
            },
        },
        "cloudfront": {
            "health_version": f"v{number}",
            "manifest_version": "manifest8",
            "sha256": "a" * 64,
        },
    }
    version = versions[kind]
    return Release(
        id=number * 32,
        project_id=project.id,
        project_key=project.key,
        owner=project.owner,
        label="Stable",
        version=version,
        artifact=artifacts[kind],
        created_at=project.created_at,
        verified_at=project.created_at,
        verification="healthy",
        checks=[
            {"name": check.name, "passed": True, "version": version}
            for check in project.health_checks
        ],
    )


def proposal_for(target):
    state = target.alias()
    return Proposal(
        id="a" * 32,
        target_id=target.project.id,
        function_name=target.resource_name,
        alias=target.alias_name,
        region=target.project.region,
        expected_version=state["FunctionVersion"],
        target_version=target.healthy.version,
        expected_revision=state["RevisionId"],
        owner=target.project.owner,
        runbook_version="connected-recovery/1.0",
        evidence_ids=["deployment", "errors", "runbook"],
        expires_at=9999999999,
        action_hash="b" * 64,
    )


@pytest.mark.parametrize("kind", ["lambda", "ecs", "codedeploy", "cloudfront"])
def test_provider_release_contracts_are_immutable_and_account_bound(kind):
    project = project_for(kind)
    release = release_for(project)
    validate_release(project, release)
    with pytest.raises(DomainError):
        validate_release(project, release.model_copy(update={"version": "latest"}))
    if kind == "ecs":
        with pytest.raises(DomainError):
            validate_release(
                project,
                release.model_copy(
                    update={"version": release.version.replace(ACCOUNT, "999999999999")}
                ),
            )


def test_lambda_uses_exact_alias_and_compare_and_swap_without_retry():
    project = project_for("lambda")
    sdk = Mock()
    sdk.get_alias.return_value = {"FunctionVersion": "9", "RevisionId": "revision9"}
    target = ADAPTERS["lambda"](
        project, release_for(project), [release_for(project)], {"lambda": sdk}
    )
    proposal = proposal_for(target)
    target.rollback(proposal)
    sdk.update_alias.assert_called_once_with(
        FunctionName="payments-dev", Name="dev", FunctionVersion="8", RevisionId="revision9"
    )
    sdk.get_alias.return_value["RevisionId"] = "newer-deployment"
    with pytest.raises(DomainError, match="changed after approval"):
        target.rollback(proposal)
    assert sdk.update_alias.call_count == 1
    sdk.get_alias.return_value["RoutingConfig"] = {"AdditionalVersionWeights": {"10": 0.1}}
    with pytest.raises(DomainError, match="Weighted"):
        target.alias()


def test_ecs_requires_digest_pinned_images_and_coordinated_deployment_guard():
    project = project_for("ecs")
    release = release_for(project)
    sdk = Mock()
    state = {
        "serviceArn": f"arn:aws:ecs:us-east-1:{ACCOUNT}:service/development/payments-dev",
        "taskDefinition": release_for(project, "9").version,
        "desiredCount": 1,
        "runningCount": 1,
        "pendingCount": 0,
        "deployments": [{"id": "d-9", "rolloutState": "COMPLETED"}],
        "deploymentController": {"type": "ECS"},
    }
    sdk.describe_services.side_effect = lambda **k: {"services": [copy.deepcopy(state)]}
    sdk.describe_task_definition.return_value = {
        "taskDefinition": {
            "taskDefinitionArn": release.version,
            "status": "ACTIVE",
            "containerDefinitions": [{"image": "registry/payments@sha256:" + "a" * 64}],
        }
    }
    sdk.update_service.return_value = {"service": {"taskDefinition": release.version}}
    target = ADAPTERS["ecs"](project, release, [release], {"ecs": sdk})
    assert target.control_checks() == release.checks
    proposal = proposal_for(target)
    with pytest.raises(DomainError, match="deployment guard"):
        target.rollback(proposal)
    sdk.update_service.assert_not_called()
    guard = Mock(spec=["assert_recovery_lock"])
    target.coordinator = guard
    target.rollback(proposal)
    guard.assert_recovery_lock.assert_called_once_with(project.key, proposal)
    sdk.update_service.assert_called_once_with(
        cluster="development", service="payments-dev", taskDefinition=release.version
    )
    sdk.describe_task_definition.return_value["taskDefinition"]["containerDefinitions"][0][
        "image"
    ] = "registry/payments:latest"
    with pytest.raises(DomainError, match="pinned by digest"):
        target.control_checks()


def test_codedeploy_binds_ec2_group_s3_version_and_finished_deployment():
    project = project_for("codedeploy")
    release = release_for(project)
    sdk, s3, guard = Mock(), Mock(), Mock(spec=["assert_recovery_lock"])
    sdk.get_deployment_group.return_value = {
        "deploymentGroupInfo": {
            "computePlatform": "Server",
            "deploymentStyle": {"deploymentType": "IN_PLACE"},
            "lastAttemptedDeployment": {"deploymentId": "d-9"},
        }
    }
    sdk.get_deployment.return_value = {
        "deploymentInfo": {
            "applicationName": "payments-dev",
            "deploymentGroupName": "development",
            "status": "Succeeded",
            "revision": {"s3Location": release_for(project, "9").artifact["s3_location"]},
        }
    }
    s3.head_object.return_value = {"VersionId": "version8", "ETag": '"' + "a" * 32 + '"'}
    sdk.create_deployment.return_value = {"deploymentId": "d-recovery"}
    target = ADAPTERS["codedeploy"](
        project, release, [release], {"codedeploy": sdk, "s3": s3}, coordinator=guard
    )
    target.control_checks()
    assert s3.head_object.call_args.kwargs["ExpectedBucketOwner"] == ACCOUNT
    result = target.rollback(proposal_for(target))
    assert result["RevisionId"] == "d-recovery"
    assert sdk.create_deployment.call_args.kwargs["revision"]["s3Location"]["version"] == "version8"
    sdk.get_deployment.return_value["deploymentInfo"]["status"] = "InProgress"
    with pytest.raises(DomainError, match="unsettled"):
        target.rollback(proposal_for(target))
    assert sdk.create_deployment.call_count == 1


def test_static_rollback_changes_only_origin_path_and_invalidates_cached_content():
    project = project_for("cloudfront")
    release = release_for(project)
    manifest = json.dumps(
        {"version": "v8", "files": [{"path": "index.html", "version_id": "index8"}]}
    ).encode()
    release.artifact["sha256"] = hashlib.sha256(manifest).hexdigest()
    cdn, s3 = Mock(), Mock()
    config = {
        "CallerReference": "fixed",
        "Enabled": True,
        "Origins": {
            "Quantity": 1,
            "Items": [
                {
                    "Id": "website",
                    "DomainName": "payments-development.s3.us-east-1.amazonaws.com",
                    "OriginPath": "/releases/v9",
                }
            ],
        },
        "DefaultCacheBehavior": {"TargetOriginId": "website"},
    }
    cdn.get_distribution.side_effect = lambda **k: {
        "ETag": "etag9",
        "Distribution": {
            "ARN": f"arn:aws:cloudfront::{ACCOUNT}:distribution/E1234567890ABC",
            "Status": "Deployed",
            "DistributionConfig": copy.deepcopy(config),
        },
    }
    cdn.update_distribution.return_value = {"ETag": "etag8"}
    s3.get_bucket_versioning.return_value = {"Status": "Enabled"}
    policy = {
        "Statement": [
            {
                "Effect": "Deny",
                "Principal": "*",
                "Action": ["s3:PutObject", "s3:DeleteObject", "s3:DeleteObjectVersion"],
                "Resource": ["arn:aws:s3:::payments-development/releases/v8/*"],
            }
        ]
    }
    s3.get_bucket_policy.return_value = {"Policy": json.dumps(policy)}
    s3.get_object.side_effect = lambda **k: {"Body": io.BytesIO(manifest)}
    s3.head_object.side_effect = lambda **k: {
        "VersionId": "manifest8" if k["Key"].endswith("release.json") else "index8"
    }
    target = ADAPTERS["cloudfront"](project, release, [release], {"cloudfront": cdn, "s3": s3})
    proposal = proposal_for(target)
    target.rollback(proposal)
    assert all(call.kwargs["ExpectedBucketOwner"] == ACCOUNT for call in s3.mock_calls)
    expected = copy.deepcopy(config)
    expected["Origins"]["Items"][0]["OriginPath"] = "/releases/v8"
    cdn.update_distribution.assert_called_once_with(
        Id="E1234567890ABC", IfMatch="etag9", DistributionConfig=expected
    )
    assert (
        cdn.create_invalidation.call_args.kwargs["InvalidationBatch"]["CallerReference"]
        == f"revertguard-{proposal.id}"
    )
    s3.get_bucket_policy.return_value = {"Policy": '{"Statement":[]}'}
    with pytest.raises(DomainError, match="Seal the exact"):
        target.rollback(proposal)
    assert cdn.update_distribution.call_count == 1
    s3.get_bucket_policy.return_value = {"Policy": json.dumps(policy)}
    for bad_files in (
        {"path": "index.html", "version_id": "index8"},
        [{"path": ["index.html"], "version_id": "index8"}],
        [{"path": "index.html", "version_id": "null"}],
        [{"path": "release.json", "version_id": "manifest8"}],
    ):
        manifest = json.dumps({"version": "v8", "files": bad_files}).encode()
        release.artifact["sha256"] = hashlib.sha256(manifest).hexdigest()
        before = s3.head_object.call_count
        with pytest.raises(DomainError) as error:
            target.rollback(proposal)
        assert error.value.code == "invalid_manifest"
        assert s3.head_object.call_count == before
        assert cdn.update_distribution.call_count == 1


@pytest.mark.parametrize(
    "registered,ready,expected,calls",
    [
        (False, True, "unknown", 0),
        (True, False, "unknown", 0),
        (True, True, "failing", 3),
    ],
)
def test_http_snapshots_distinguish_skipped_checks_from_failures(
    registered, ready, expected, calls
):
    project = project_for("ecs")
    healthy, running = release_for(project), release_for(project, "9")
    probe = Mock(return_value=False)
    target = ADAPTERS["ecs"](
        project, healthy, [healthy, running] if registered else [healthy], {}, http_probe=probe
    )
    target.alias = lambda: {
        "FunctionVersion": running.version,
        "RevisionId": "r9",
        "DeploymentReady": ready,
    }
    assert target.snapshot().health == expected
    assert probe.call_count == calls


def test_nonrunning_http_baseline_is_not_represented_as_fresh_health_checks():
    project = project_for("ecs")
    release = release_for(project)
    target = ADAPTERS["ecs"](project, release, [release], {}, http_probe=Mock())
    target.alias = lambda: {
        "FunctionVersion": release_for(project, "9").version,
        "RevisionId": "r9",
        "DeploymentReady": True,
    }
    assert not any(row["passed"] for row in target.checks(release.version))
    target.http_probe.assert_not_called()
    release.verification = "unverified"
    with pytest.raises(DomainError, match="verification while"):
        target.control_checks()


@pytest.mark.parametrize("body", [b"not-json", b'{"healthy":1}', b"x" * 16001])
def test_lambda_health_contract_fails_closed_and_closes_streams(body):
    project = project_for("lambda")
    release = release_for(project)
    sdk = Mock()
    streams = []

    def invoke(**kwargs):
        stream = io.BytesIO(body)
        streams.append(stream)
        return {"Payload": stream, "ExecutedVersion": "8"}

    sdk.invoke.side_effect = invoke
    target = ADAPTERS["lambda"](project, release, [release], {"lambda": sdk})
    assert not any(row["passed"] for row in target.checks("8"))
    assert all(stream.closed for stream in streams)
