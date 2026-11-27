"""Stage a real failing version of the isolated RevertGuard sandbox for a demo."""

import argparse
import io
import zipfile

import boto3
from botocore.config import Config


def archive(source):
    result = io.BytesIO()
    with zipfile.ZipFile(result, "w", zipfile.ZIP_DEFLATED) as package:
        package.writestr("index.py", source)
    return result.getvalue()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", default="revertguard-deploy")
    args = parser.parse_args()
    session = boto3.Session(profile_name=args.profile, region_name="us-east-1")
    stack = session.client("cloudformation").describe_stacks(StackName="RevertGuardDev")["Stacks"][
        0
    ]
    outputs = {item["OutputKey"]: item["OutputValue"] for item in stack["Outputs"]}
    function = outputs["SandboxFunction"]
    if function != "revertguard-checkout-dev":
        raise RuntimeError("Refusing to stage any function except the RevertGuard sandbox")
    client = session.client("lambda", config=Config(retries={"total_max_attempts": 1}))
    # Preserve the exact published healthy package; restore $LATEST after staging the bad version.
    from urllib.request import urlopen

    original = client.get_function(FunctionName=function, Qualifier=outputs["HealthyVersion"])
    with urlopen(original["Code"]["Location"], timeout=20) as response:
        healthy = response.read(1024 * 1024)
    failing = """import json
def handler(event, context):
    print('ERROR ValueError: pricing configuration missing after deployment')
    return {'statusCode': 500, 'healthy': False, 'check': event.get('check'),
            'version': context.function_version}
"""
    current = client.get_alias(FunctionName=function, Name="dev")
    try:
        bad = client.update_function_code(
            FunctionName=function, ZipFile=archive(failing), Publish=True
        )
        client.get_waiter("function_updated_v2").wait(FunctionName=function)
        client.update_alias(
            FunctionName=function,
            Name="dev",
            FunctionVersion=bad["Version"],
            RevisionId=current["RevisionId"],
        )
    finally:
        client.update_function_code(FunctionName=function, ZipFile=healthy)
        client.get_waiter("function_updated_v2").wait(FunctionName=function)
    print(
        f"Staged failing version {bad['Version']} on {function}:dev. "
        f"Approved healthy version remains {outputs['HealthyVersion']}."
    )


if __name__ == "__main__":
    main()
