"""Read-only AWS IAM simulation of synthetic cases. Does not create/attach any policy."""

import argparse
import json
from datetime import UTC, datetime
from pathlib import Path

import boto3
from botocore.config import Config

from infra.iam_cases import cases
from infra.iam_policies import policies


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", required=True)
    parser.add_argument("--account", required=True)
    parser.add_argument("--output", default=".cloud-build/restricted-iam/simulation.json")
    args = parser.parse_args()
    session = boto3.Session(profile_name=args.profile, region_name="us-east-1")
    options = Config(retries={"total_max_attempts": 1}, connect_timeout=5, read_timeout=10)
    identity = session.client("sts", config=options).get_caller_identity()
    if identity["Account"] != args.account:
        raise SystemExit("Refusing IAM simulation in a different account")
    client = session.client("iam", config=options)
    # Fictional bindings exercise exact-ID matching. They are never used to provision resources.
    prepared = policies(args.account, "abc123def", "E1ABCDEFGH")
    hypothetical_identity = {
        "Version": "2012-10-17",
        "Statement": [
            {
                "Effect": "Allow",
                "Action": "*",
                "Resource": "*",
            }
        ],
    }
    results = []
    for case in cases(args.account):
        response = client.simulate_custom_policy(
            PolicyInputList=[json.dumps(hypothetical_identity)],
            PermissionsBoundaryPolicyInputList=[json.dumps(prepared[case["policy"]])],
            ActionNames=[case["action"]],
            ResourceArns=[case["resource"]],
            ContextEntries=[
                {
                    "ContextKeyName": key,
                    "ContextKeyValues": [value],
                    "ContextKeyType": "string",
                }
                for key, value in case["context"].items()
            ],
        )
        decision = response["EvaluationResults"][0]["EvalDecision"]
        actual = "allowed" if decision == "allowed" else "denied"
        results.append(
            {
                "name": case["name"],
                "expected": case["expected"],
                "decision": decision,
                "passed": actual == case["expected"],
            }
        )
    report = {
        "checked_at": datetime.now(UTC).isoformat(),
        "evaluator": "AWS IAM SimulateCustomPolicy",
        "scope": "Synthetic identity and resource IDs; boundary documents only. No roles changed.",
        "live_resource_authorization_verified": False,
        "cases": results,
    }
    path = Path(args.output)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, indent=2) + "\n")
    failures = [r["name"] for r in results if not r["passed"]]
    print(f"AWS IAM simulation: {len(results) - len(failures)}/{len(results)} cases passed.")
    if failures:
        raise SystemExit("Unexpected IAM decisions: " + ", ".join(failures))


if __name__ == "__main__":
    main()
