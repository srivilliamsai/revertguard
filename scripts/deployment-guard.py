"""CI invokes its project guard; CI receives no approval-table write access."""

import argparse
import json
import re
from pathlib import Path

from revertguard.connection_manifest import normalize_plans


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["acquire", "release"])
    parser.add_argument("--plan", required=True, type=Path)
    parser.add_argument("--broker-arn", required=True)
    parser.add_argument("--profile", required=True)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--expected-version")
    args = parser.parse_args()
    plans = normalize_plans(json.loads(args.plan.read_text()))
    if len(plans) != 1 or plans[0]["project"]["connection"]["kind"] not in {"ecs", "codedeploy"}:
        parser.error("Choose one ECS or CodeDeploy project's plan")
    plan = plans[0]
    project = plan["project"]
    expected = (
        f"arn:aws:lambda:{project['region']}:{project['account_id']}:function:"
        f"[A-Za-z0-9_-]+-{plan['project_key'][:12]}-guard"
    )
    if not re.fullmatch(expected, args.broker_arn):
        parser.error("Use this project's guard ARN from the reviewed stack outputs")
    if args.action == "release" and not args.expected_version:
        parser.error("Releasing a guard requires --expected-version")

    import boto3
    from botocore.config import Config

    session = boto3.Session(profile_name=args.profile, region_name=project["region"])
    config = Config(connect_timeout=3, read_timeout=25, retries={"total_max_attempts": 1})
    if (
        session.client("sts", config=config).get_caller_identity()["Account"]
        != project["account_id"]
    ):
        parser.error("The CI identity must use the reviewed AWS account")
    payload = {"action": args.action, "run_id": args.run_id}
    if args.expected_version:
        payload["expected_version"] = args.expected_version
    response = session.client("lambda", config=config).invoke(
        FunctionName=args.broker_arn,
        InvocationType="RequestResponse",
        Payload=json.dumps(payload).encode(),
    )
    if response.get("FunctionError"):
        parser.error("The project guard rejected this operation; keep deployment stopped")
    body = json.loads(response["Payload"].read(4000))
    print(json.dumps({key: body[key] for key in ["acquired", "released", "run_id"] if key in body}))


if __name__ == "__main__":
    main()
