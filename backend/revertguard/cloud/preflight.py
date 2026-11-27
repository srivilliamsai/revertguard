"""Read-only AWS readiness check. Never creates resources or invokes a model."""

import argparse
import json

import boto3
from botocore.exceptions import BotoCoreError, ClientError


def check(profile="revertguard", session=None):
    try:
        session = session or boto3.Session(profile_name=profile, region_name="us-east-1")
        if session.get_credentials() is None:
            raise RuntimeError("No AWS login is configured.")
        identity = session.client("sts").get_caller_identity()
        if identity["Arn"].endswith(":root"):
            raise RuntimeError("Use an IAM deployment identity with MFA instead of root.")
        bedrock = session.client("bedrock")
        availability = bedrock.get_foundation_model_availability(modelId="amazon.nova-2-lite-v1:0")
        if any(
            availability.get(field) != expected
            for field, expected in {
                "authorizationStatus": "AUTHORIZED",
                "entitlementAvailability": "AVAILABLE",
                "regionAvailability": "AVAILABLE",
            }.items()
        ):
            raise RuntimeError("Nova 2 Lite is not available to this identity and region.")
        bedrock.get_inference_profile(inferenceProfileIdentifier="us.amazon.nova-2-lite-v1:0")
        session.client("cloudformation").describe_type(
            Type="RESOURCE", TypeName="AWS::BedrockAgentCore::Harness"
        )
        return {
            "ready": True,
            "region": "us-east-1",
            "profile": profile,
            "account": identity["Account"],
            "identity": identity["Arn"],
            "checks": [
                "temporary credentials",
                "deployment identity",
                "Nova availability",
                "US inference profile",
                "native harness resource",
            ],
            "paid_model_invocations": 0,
        }
    except (BotoCoreError, ClientError, RuntimeError) as error:
        reason = str(error) if isinstance(error, RuntimeError) else type(error).__name__
        return {
            "ready": False,
            "profile": profile,
            "region": "us-east-1",
            "reason": reason,
            "next_step": ".tools/aws login --profile revertguard --region us-east-1",
            "paid_model_invocations": 0,
        }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", default="revertguard")
    args = parser.parse_args()
    result = check(args.profile)
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["ready"] else 1)


if __name__ == "__main__":
    main()
