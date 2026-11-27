"""Deploy with the reviewed identity, then configure AgentCore-owned runtime logs."""

import argparse
import json
import re
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

import boto3
from botocore.config import Config

ROOT = Path(__file__).resolve().parents[1]
REGION = "us-east-1"
STACK = "RevertGuardDev"
CONFIG = Config(retries={"total_max_attempts": 1}, connect_timeout=5, read_timeout=20)


def checked_identity(session, expected_account):
    caller = session.client("sts", config=CONFIG).get_caller_identity()
    expected = f"arn:aws:sts::{expected_account}:assumed-role/RevertGuardDeployment/"
    if caller["Account"] != expected_account or not caller["Arn"].startswith(expected):
        raise RuntimeError("Use the reviewed RevertGuardDeployment identity for deployment")


def runtime_log_name(runtime_id):
    if not re.fullmatch(
        r"harness_RevertGuard_(?:Investigator|Project_[a-f0-9]{12})-[A-Za-z0-9]+", runtime_id
    ):
        raise RuntimeError("Refusing to configure logs outside the RevertGuard runtime")
    return f"/aws/bedrock-agentcore/runtimes/{runtime_id}-DEFAULT"


def configure_log_group(logs, name, key_arn, evidence_path):
    prefix, suffix = "/aws/bedrock-agentcore/runtimes/", "-DEFAULT"
    if not name.startswith(prefix) or not name.endswith(suffix):
        raise RuntimeError("Refusing to configure an unrelated log group")
    if runtime_log_name(name[len(prefix) : -len(suffix)]) != name:
        raise RuntimeError("The runtime log group name does not match")

    def describe():
        groups = logs.describe_log_groups(logGroupNamePrefix=name)["logGroups"]
        matches = [g for g in groups if g["logGroupName"] == name]
        if len(matches) != 1:
            raise RuntimeError("The exact AgentCore-created log group must already exist")
        return matches[0]

    before = describe()
    if before.get("kmsKeyId") not in (None, key_arn):
        raise RuntimeError("Refusing to replace an unexpected log encryption key")
    evidence = {
        "checked_at": datetime.now(UTC).isoformat(),
        "status": "CONFIGURATION_STARTED",
        "log_group_name": name,
        "kms_key_arn": key_arn,
        "retention_days": 14,
        "before": {k: before.get(k) for k in ("kmsKeyId", "retentionInDays")},
        "submitted_operations": [],
        "model_invocations": 0,
    }

    def persist():
        evidence_path.parent.mkdir(parents=True, exist_ok=True)
        evidence_path.write_text(json.dumps(evidence, indent=2) + "\n")

    persist()
    # Persist each submission before calling AWS. On any uncertain failure, stop;
    # a subsequent run inspects actual state and skips already-applied settings.
    if before.get("kmsKeyId") != key_arn:
        evidence["submitted_operations"].append("AssociateKmsKey")
        persist()
        logs.associate_kms_key(logGroupName=name, kmsKeyId=key_arn)
    if before.get("retentionInDays") != 14:
        evidence["submitted_operations"].append("PutRetentionPolicy")
        persist()
        logs.put_retention_policy(logGroupName=name, retentionInDays=14)
    after = describe()
    if after.get("kmsKeyId") != key_arn or after.get("retentionInDays") != 14:
        raise RuntimeError("Runtime log encryption and retention are not yet verified")
    evidence["status"] = "VERIFIED"
    evidence["after"] = {k: after[k] for k in ("kmsKeyId", "retentionInDays")}
    persist()
    return evidence


def finish_logging_setup(session):
    cf = session.client("cloudformation", config=CONFIG)
    stack = cf.describe_stacks(StackName=STACK)["Stacks"][0]
    if stack["StackStatus"] not in ("CREATE_COMPLETE", "UPDATE_COMPLETE"):
        raise RuntimeError("The application stack must complete before logging setup")
    outputs = {v["OutputKey"]: v["OutputValue"] for v in stack["Outputs"]}
    if not {"HarnessId", "HarnessArn"}.issubset(outputs):
        raise RuntimeError("The application stack must expose its exact native Harness outputs")
    control = session.client("bedrock-agentcore-control", config=CONFIG)
    key_id = cf.describe_stack_resource(
        StackName=stack["StackId"], LogicalResourceId="EncryptionB687BDBB"
    )["StackResourceDetail"]["PhysicalResourceId"]
    key = session.client("kms", config=CONFIG).describe_key(KeyId=key_id)["KeyMetadata"]
    if key["KeyState"] != "Enabled":
        raise RuntimeError("The application encryption key must be enabled")
    for output, harness_id in outputs.items():
        if output != "HarnessId" and not re.fullmatch(r"Project[a-f0-9]{12}HarnessId", output):
            continue
        harness = control.get_harness(harnessId=harness_id)["harness"]
        if (
            harness["status"] != "READY"
            or harness["arn"] != outputs[output.removesuffix("Id") + "Arn"]
        ):
            raise RuntimeError("The exact deployed Harness must be ready")
        native = harness["environment"]["agentCoreRuntimeEnvironment"]
        name = runtime_log_name(native["agentRuntimeId"])
        filename = (
            "runtime-logging-setup.json" if output == "HarnessId" else f"{output}-logging.json"
        )
        result = configure_log_group(
            session.client("logs", config=CONFIG),
            name,
            key["Arn"],
            ROOT / ".cloud-build" / filename,
        )
        print(json.dumps(result, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--profile", required=True)
    args, _ = parser.parse_known_args()
    manifest = json.loads((ROOT / ".cloud-build/restricted-iam/manifest.json").read_text())
    account = manifest["account"]
    if not re.fullmatch(r"\d{12}", account) or manifest["region"] != REGION:
        raise RuntimeError("Prepare the reviewed account and region before deployment")
    session = boto3.Session(profile_name=args.profile, region_name=REGION)
    checked_identity(session, account)
    subprocess.run(
        [
            str(ROOT / "node_modules/.bin/cdk"),
            "deploy",
            STACK,
            "--toolkit-stack-name",
            "RevertGuardToolkit",
            "--outputs-file",
            "infra/outputs.json",
            *sys.argv[1:],
        ],
        cwd=ROOT,
        check=True,
    )
    finish_logging_setup(session)


if __name__ == "__main__":
    main()
