"""Post-deployment logging controls; Stubber tests are not AWS service proof."""

import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace

import boto3
import pytest
from botocore.stub import Stubber

ROOT = Path(__file__).resolve().parents[3]
SPEC = importlib.util.spec_from_file_location("cloud_deploy", ROOT / "scripts/cloud-deploy.py")
deploy = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(deploy)
NAME = "/aws/bedrock-agentcore/runtimes/harness_RevertGuard_Investigator-example1-DEFAULT"
KEY = "arn:aws:kms:us-east-1:123456789012:key/example"


@pytest.fixture
def logs():
    client = boto3.client(
        "logs",
        region_name="us-east-1",
        aws_access_key_id="test",
        aws_secret_access_key="test",
    )
    with Stubber(client) as stub:
        yield client, stub
        stub.assert_no_pending_responses()


def describe(stub, **configuration):
    stub.add_response(
        "describe_log_groups",
        {"logGroups": [{"logGroupName": NAME, **configuration}]},
        {"logGroupNamePrefix": NAME},
    )


def test_existing_correct_log_settings_require_no_mutations(logs, tmp_path):
    client, stub = logs
    for _ in range(2):
        describe(stub, kmsKeyId=KEY, retentionInDays=14)
    result = deploy.configure_log_group(client, NAME, KEY, tmp_path / "evidence.json")
    assert result["status"] == "VERIFIED"
    assert result["submitted_operations"] == []


def test_configures_existing_service_group_without_creating_or_deleting_it(logs, tmp_path):
    client, stub = logs
    describe(stub)
    stub.add_response("associate_kms_key", {}, {"logGroupName": NAME, "kmsKeyId": KEY})
    stub.add_response("put_retention_policy", {}, {"logGroupName": NAME, "retentionInDays": 14})
    describe(stub, kmsKeyId=KEY, retentionInDays=14)
    path = tmp_path / "evidence.json"
    deploy.configure_log_group(client, NAME, KEY, path)
    assert json.loads(path.read_text())["status"] == "VERIFIED"


def test_refuses_to_override_an_unexpected_encryption_key(logs, tmp_path):
    client, stub = logs
    describe(stub, kmsKeyId=KEY + "-other")
    with pytest.raises(RuntimeError, match="unexpected log encryption key"):
        deploy.configure_log_group(client, NAME, KEY, tmp_path / "evidence.json")
    assert not (tmp_path / "evidence.json").exists()


@pytest.mark.parametrize("name", ["/aws/lambda/production", NAME.replace("RevertGuard", "Other")])
def test_refuses_unrelated_log_groups_before_any_aws_call(logs, tmp_path, name):
    client, _ = logs
    with pytest.raises(RuntimeError, match="Refusing"):
        deploy.configure_log_group(client, name, KEY, tmp_path / "evidence.json")


@pytest.mark.parametrize(
    "arn",
    [
        "arn:aws:iam::123456789012:root",
        "arn:aws:sts::123456789012:assumed-role/OtherRole/session",
        "arn:aws:sts::999999999999:assumed-role/RevertGuardDeployment/session",
    ],
)
def test_deployment_rejects_owner_wrong_role_and_wrong_account(arn):
    session = SimpleNamespace(
        client=lambda *args, **kwargs: SimpleNamespace(
            get_caller_identity=lambda: {"Account": arn.split(":")[4], "Arn": arn}
        )
    )
    with pytest.raises(RuntimeError, match="reviewed RevertGuardDeployment"):
        deploy.checked_identity(session, "123456789012")


def test_logging_accepts_only_the_default_or_scoped_project_runtime_names():
    assert (
        deploy.runtime_log_name("harness_RevertGuard_Project_abcdef123456-example")
        == "/aws/bedrock-agentcore/runtimes/"
        "harness_RevertGuard_Project_abcdef123456-example-DEFAULT"
    )
    with pytest.raises(RuntimeError):
        deploy.runtime_log_name("harness_RevertGuard_Project_arbitrary-example")
