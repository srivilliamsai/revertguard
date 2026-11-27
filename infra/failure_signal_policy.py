"""Prepare an existing-stack IAM upgrade locally; never performs an owner write."""

import argparse
import copy
import hashlib
import json
from pathlib import Path


def upgrade(template, account):
    if len(account) != 12 or not account.isdigit():
        raise ValueError("Choose the exact deployment account")
    result = copy.deepcopy(template)
    policy = result["Resources"]["BuildPolicy"]["Properties"]["PolicyDocument"]
    statements = policy["Statement"]
    managed = next(row for row in statements if "cloudformation:*" in row["Action"])
    expected = f"arn:aws:cloudformation:us-east-1:{account}:stack/RevertGuardDev/*"
    if expected not in managed["Resource"]:
        raise ValueError(
            "The source must be the reviewed existing RevertGuardDev identity template"
        )
    # These broad setup grants were needed for initial provisioning. Existing
    # runtime updates remain available; adding a new native project needs its
    # own reviewed setup permissions and application runtime boundary.
    retired = {
        "bedrock-agentcore:CreateHarness",
        "bedrock-agentcore:CreateGateway",
        "bedrock-agentcore:CreatePolicyEngine",
        "cloudfront:CreateFunction",
    }
    for row in statements:
        if row.get("Resource") == "*" and isinstance(row["Action"], list):
            row["Action"] = [action for action in row["Action"] if action not in retired]
    for action in ["events:*", "cloudwatch:*"]:
        if action not in managed["Action"]:
            managed["Action"].append(action)
    for resource in [
        f"arn:aws:events:us-east-1:{account}:rule/RevertGuardDev-*",
        f"arn:aws:cloudwatch:us-east-1:{account}:alarm:RevertGuardDev-*",
    ]:
        if resource not in managed["Resource"]:
            managed["Resource"].append(resource)
    if len(json.dumps(policy, separators=(",", ":"))) > 6144:
        raise ValueError("The managed build policy exceeds AWS's size limit")
    for key in set(template["Resources"]) - {"BuildPolicy"}:
        if result["Resources"][key] != template["Resources"][key]:
            raise ValueError("The upgrade must preserve all other identity resources")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--account", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    source = args.source.read_bytes()
    result = upgrade(json.loads(source), args.account)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n")
    print(
        json.dumps(
            {
                "output": str(args.output),
                "source_sha256": hashlib.sha256(source).hexdigest(),
                "changed_resources": ["BuildPolicy"],
                "owner_write_performed": False,
            }
        )
    )


if __name__ == "__main__":
    main()
