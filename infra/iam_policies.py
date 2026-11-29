"""Prepare restricted IAM documents locally. This module never creates AWS resources."""

import argparse
import copy
import hashlib
import json
import os
import re
import subprocess
from pathlib import Path

import yaml

QUALIFIER = "revertgrd"
REGION = "us-east-1"


def statement(sid, actions, resources, condition=None, effect="Allow"):
    item = {"Sid": sid, "Effect": effect, "Action": actions, "Resource": resources}
    if condition:
        item["Condition"] = condition
    return item


def document(statements):
    return {"Version": "2012-10-17", "Statement": statements}


def compact(policy):
    """Keep the actual managed document below AWS's 6,144-character quota."""
    for item in policy["Statement"]:
        item.pop("Sid", None)
        for key in ("Action", "Resource"):
            if isinstance(item.get(key), list) and len(item[key]) == 1:
                item[key] = item[key][0]
    return policy


def policies(account, api_id=None, oac_id=None):
    if not re.fullmatch(r"\d{12}", account):
        raise ValueError("An exact 12-digit account ID is required")
    for value in (api_id, oac_id):
        if value is not None and not re.fullmatch(r"[A-Za-z0-9]{5,30}", value):
            raise ValueError("Resource bindings must be exact IDs without wildcards")

    def arn(service, name, region=REGION):
        return f"arn:aws:{service}:{region}:{account}:{name}"

    runtime_boundary = arn("iam", "policy/RevertGuardRuntimeBoundary", "")
    runtime_roles = arn("iam", "role/revertguard/runtime/*", "")
    bootstrap_roles = arn("iam", f"role/cdk-{QUALIFIER}-*", "")
    owned_s3 = [
        "arn:aws:s3:::revertguarddev-*",
        f"arn:aws:s3:::cdk-{QUALIFIER}-assets-{account}-{REGION}*",
    ]
    logs = [
        arn("logs", "log-group:RevertGuardDev*"),
        arn("logs", "log-group:/aws/lambda/RevertGuardDev*"),
        arn("logs", "log-group:/aws/lambda/revertguard-checkout-dev*"),
        arn("logs", "log-group:/aws/bedrock-agentcore/runtimes/harness_RevertGuard*"),
    ]
    functions = [
        arn("lambda", "function:RevertGuardDev*"),
        arn("lambda", "function:revertguard-checkout-dev*"),
    ]
    agent_resources = [
        arn("bedrock-agentcore", resource)
        for resource in (
            "harness/RevertGuard_*",
            "runtime/harness_RevertGuard*",
            "gateway/revertguard-tools-*",
            "policy-engine/RevertGuardRules*",
            "workload-identity-directory/default/workload-identity/harness_RevertGuard*",
        )
    ]
    identity_directory = arn("bedrock-agentcore", "workload-identity-directory/default")
    gateway_identity = arn(
        "bedrock-agentcore",
        "workload-identity-directory/default/workload-identity/revertguard-tools-*",
    )
    project_tag = {"StringEquals": {"aws:ResourceTag/project": "revertguard"}}
    tagged = [
        arn("kms", "key/*"),
        arn("cognito-idp", "userpool/*"),
        arn("bedrock", "guardrail/*"),
        arn("cloudfront", "distribution/*", ""),
    ]
    tables = [arn("dynamodb", "table/RevertGuardDev*")]
    queues = [arn("sqs", "RevertGuardDev*")]
    global_runtime = statement(
        "RuntimeTelemetry",
        [
            "ecr-public:GetAuthorizationToken",
            "sts:GetServiceBearerToken",
            "xray:PutTraceSegments",
            "xray:PutTelemetryRecords",
            "xray:GetSamplingRules",
            "xray:GetSamplingTargets",
        ],
        ["*"],
    )
    metrics = statement(
        "AgentMetrics",
        ["cloudwatch:PutMetricData"],
        ["*"],
        {"StringEquals": {"cloudwatch:namespace": "bedrock-agentcore"}},
    )
    runtime = document(
        [
            statement(
                "State",
                [
                    "dynamodb:GetItem",
                    "dynamodb:PutItem",
                    "dynamodb:UpdateItem",
                    "dynamodb:DeleteItem",
                    "dynamodb:Query",
                    "dynamodb:Scan",
                    "dynamodb:DescribeTable",
                    "dynamodb:BatchGetItem",
                    "dynamodb:BatchWriteItem",
                    "dynamodb:ConditionCheckItem",
                    "dynamodb:DescribeStream",
                    "dynamodb:GetRecords",
                    "dynamodb:GetShardIterator",
                ],
                tables,
            ),
            statement(
                "RegistrationDirectoryRead",
                ["cognito-idp:AdminGetUser"],
                [arn("cognito-idp", "userpool/*")],
                project_tag,
            ),
            statement("StreamDiscovery", ["dynamodb:ListStreams"], ["*"]),
            statement(
                "Queues",
                [
                    "sqs:SendMessage",
                    "sqs:ReceiveMessage",
                    "sqs:DeleteMessage",
                    "sqs:GetQueueAttributes",
                    "sqs:ChangeMessageVisibility",
                ],
                queues,
            ),
            statement(
                "LocalAssets", ["s3:*"], owned_s3, {"StringEquals": {"s3:ResourceAccount": account}}
            ),
            statement("FunctionReads", ["lambda:InvokeFunction", "lambda:GetAlias"], functions),
            statement(
                "DevelopmentFunctionAliasUpdate",
                ["lambda:UpdateAlias"],
                # Lambda authorizes this operation on the unqualified function.
                # Runtime config and the authenticated controller require dev.
                [arn("lambda", "function:revertguard-checkout-dev")],
            ),
            statement(
                "Logs",
                [
                    "logs:CreateLogGroup",
                    "logs:CreateLogStream",
                    "logs:DescribeLogStreams",
                    "logs:PutLogEvents",
                    "logs:FilterLogEvents",
                    "logs:PutResourcePolicy",
                ],
                logs,
            ),
            statement(
                "LogDiscovery",
                ["logs:DescribeLogGroups"],
                ["*"],
                {"StringEquals": {"aws:RequestedRegion": REGION}},
            ),
            statement(
                "NativeAgent",
                [
                    "bedrock-agentcore:InvokeHarness",
                    "bedrock-agentcore:InvokeAgentRuntime",
                    "bedrock-agentcore:InvokeGateway",
                    "bedrock-agentcore:GetWorkloadAccessToken",
                    "bedrock-agentcore:GetWorkloadAccessTokenForJWT",
                ],
                agent_resources + [identity_directory],
            ),
            statement(
                "GatewayPolicyRead",
                ["bedrock-agentcore:GetPolicyEngine"],
                [arn("bedrock-agentcore", "policy-engine/RevertGuardRules*")],
            ),
            statement(
                "GatewayPolicyEvaluation",
                [
                    "bedrock-agentcore:AuthorizeAction",
                    "bedrock-agentcore:PartiallyAuthorizeActions",
                ],
                [
                    arn("bedrock-agentcore", "policy-engine/RevertGuardRules*"),
                    arn("bedrock-agentcore", "gateway/revertguard-tools-*"),
                ],
            ),
            statement(
                "NovaOnly",
                ["bedrock:InvokeModel", "bedrock:InvokeModelWithResponseStream"],
                [
                    f"arn:aws:bedrock:{r}::foundation-model/amazon.nova-2-lite-v1:0"
                    for r in ("us-east-1", "us-east-2", "us-west-2")
                ]
                + [arn("bedrock", "inference-profile/us.amazon.nova-2-lite-v1:0")],
            ),
            statement("Screening", ["bedrock:ApplyGuardrail"], [arn("bedrock", "guardrail/*")]),
            statement(
                "ProjectKey",
                [
                    "kms:Encrypt",
                    "kms:Decrypt",
                    "kms:ReEncrypt*",
                    "kms:GenerateDataKey*",
                    "kms:DescribeKey",
                ],
                [arn("kms", "key/*")],
                project_tag,
            ),
            statement(
                "AssetInvalidation",
                ["cloudfront:CreateInvalidation", "cloudfront:GetInvalidation"],
                [arn("cloudfront", "distribution/*", "")],
                project_tag,
            ),
            global_runtime,
            metrics,
            statement(
                "NoEscalation",
                ["iam:*", "sts:AssumeRole*", "bedrock-agentcore:InvokeAgentRuntimeCommand*"],
                ["*"],
                effect="Deny",
            ),
        ]
    )
    named = (
        functions
        + tables
        + queues
        + logs
        + agent_resources
        + [gateway_identity]
        + [
            arn("lambda", "layer:RevertGuardDev*"),
            arn("ecr", f"repository/cdk-{QUALIFIER}-container-assets-{account}-{REGION}"),
            arn("ssm", f"parameter/cdk-bootstrap/{QUALIFIER}/version"),
            arn("cloudfront", "function/RevertGuardDev*", ""),
            arn("budgets", "budget/RevertGuardBuild", ""),
        ]
        # Owner setup remains manual; application deployment needs only its own stack.
        + [arn("cloudformation", "stack/RevertGuardDev/*")]
    )
    create_runtime = statement(
        "CreateRuntimeRoles",
        ["iam:CreateRole", "iam:PutRolePermissionsBoundary"],
        [runtime_roles],
        {"StringEquals": {"iam:PermissionsBoundary": runtime_boundary}},
    )
    build = document(
        [
            statement(
                "ProjectResources",
                [
                    "cloudformation:*",
                    "lambda:*",
                    "dynamodb:*",
                    "sqs:*",
                    "logs:*",
                    "ecr:*",
                    "ssm:*",
                    "bedrock-agentcore:*",
                    "cloudfront:*",
                    "budgets:*",
                ],
                named,
            ),
            statement(
                "CreateBuckets",
                ["s3:CreateBucket"],
                owned_s3,
                {"Null": {"s3:LocationConstraint": "true"}},
            ),
            statement(
                "OwnedBuckets",
                ["s3:*"],
                owned_s3,
                {"StringEquals": {"s3:ResourceAccount": account}},
            ),
            statement(
                "TaggedResources",
                ["kms:*", "cognito-idp:*", "bedrock:*", "cloudfront:*"],
                tagged,
                project_tag,
            ),
            statement(
                "TaggedCreates",
                [
                    "kms:CreateKey",
                    "cognito-idp:CreateUserPool",
                    "bedrock:CreateGuardrail",
                    "cloudfront:CreateDistribution",
                    "cloudfront:CreateFunction",
                    "bedrock-agentcore:CreateHarness",
                    # Runtime creation also authorizes creation of its default
                    # endpoint before an actual runtime ID exists. Both checks
                    # use this same tagged creation request.
                    "bedrock-agentcore:CreateAgentRuntime*",
                    "bedrock-agentcore:CreateGateway",
                    "bedrock-agentcore:CreatePolicyEngine",
                ],
                ["*"],
                {
                    "StringEquals": {
                        "aws:RequestTag/project": "revertguard",
                        "aws:RequestedRegion": REGION,
                    }
                },
            ),
            statement(
                "MappingLifecycle",
                # All four singular mapping lifecycle operations support the
                # trusted FunctionArn context, including account and region.
                ["lambda:*EventSourceMapping"],
                ["*"],
                {"ArnLike": {"lambda:FunctionArn": functions}},
            ),
            statement(
                "ProjectCreateTags",
                ["bedrock-agentcore:TagResource", "cloudfront:TagResource", "lambda:TagResource"],
                [
                    arn("bedrock-agentcore", "*"),
                    arn("cloudfront", "*", ""),
                    arn("lambda", "event-source-mapping:*"),
                ],
                {
                    "StringEquals": {"aws:RequestTag/project": "revertguard"},
                    "StringEqualsIfExists": {"aws:ResourceTag/project": "revertguard"},
                },
            ),
            statement(
                "OwnedMappingTags",
                # Tag APIs do not supply lambda:FunctionArn. New mappings use
                # the project request tag above; existing ones must already
                # have our project tag and cannot be relabelled as another project.
                ["lambda:TagResource", "lambda:UntagResource", "lambda:ListTags"],
                [arn("lambda", "event-source-mapping:*")],
                {
                    "StringEquals": {"aws:ResourceTag/project": "revertguard"},
                    "StringEqualsIfExists": {"aws:RequestTag/project": "revertguard"},
                },
            ),
            create_runtime,
            statement(
                "WorkloadIdentityParent",
                # Each child lifecycle API authorizes both this parent and the
                # separately scoped project identity ARN. No directory management.
                ["bedrock-agentcore:*WorkloadIdentity"],
                [identity_directory],
            ),
            statement(
                "RoleLifecycle",
                [
                    "iam:GetRole*",
                    "iam:DeleteRole",
                    "iam:UpdateAssumeRolePolicy",
                    "iam:List*RolePolicies",
                    "iam:PutRolePolicy",
                    "iam:DeleteRolePolicy",
                    # Exactly TagRole and UntagRole; IAM action matching ignores case.
                    "iam:*tagRole",
                ],
                [runtime_roles],
            ),
            statement(
                "ApprovedPolicyAttachments",
                ["iam:AttachRolePolicy", "iam:DetachRolePolicy"],
                [runtime_roles],
                {
                    "ArnEquals": {
                        "iam:PolicyARN": (
                            "arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole"
                        )
                    }
                },
            ),
            statement(
                "PassRuntimeRoles",
                ["iam:PassRole"],
                [runtime_roles],
                {
                    "StringEquals": {
                        "iam:PassedToService": [
                            "lambda.amazonaws.com",
                            "bedrock-agentcore.amazonaws.com",
                        ]
                    }
                },
            ),
            statement(
                "PassFormationRole",
                ["iam:PassRole"],
                [arn("iam", f"role/cdk-{QUALIFIER}-cfn-exec-role-{account}-{REGION}", "")],
                {"StringEquals": {"iam:PassedToService": "cloudformation.amazonaws.com"}},
            ),
            statement("UseBootstrapRoles", ["sts:AssumeRole"], [bootstrap_roles]),
            statement(
                "Discovery",
                [
                    # Stack reads remain scoped to RevertGuardDev above. Schema
                    # inspection and account-wide stack listing use owner read access.
                    "logs:DescribeLogGroups",
                    "ecr:GetAuthorizationToken",
                    "bedrock:GetFoundationModelAvailability",
                    "bedrock:GetInferenceProfile",
                    # A missing mapping has no FunctionArn context. Read-only
                    # regional lookup lets rollback polling observe NotFound;
                    # creation, update and deletion still require a project function.
                    "lambda:GetEventSourceMapping",
                ],
                ["*"],
                {"StringEquals": {"aws:RequestedRegion": REGION}},
            ),
            statement(
                "NeverRemoveBoundary", ["iam:DeleteRolePermissionsBoundary"], ["*"], effect="Deny"
            ),
        ]
    )
    if api_id:
        build["Statement"].append(
            statement(
                "BoundApi",
                # API Gateway also checks dedicated tagging actions on stage
                # creation. Keep all management limited to this exact bound API.
                ["apigateway:*"],
                [
                    f"arn:aws:apigateway:us-east-1::/apis/{api_id}",
                    f"arn:aws:apigateway:us-east-1::/apis/{api_id}/*",
                ],
            )
        )
    if oac_id:
        build["Statement"].append(
            statement(
                "BoundOrigin",
                ["cloudfront:GetOriginAccessControl"],
                [arn("cloudfront", f"origin-access-control/{oac_id}", "")],
            )
        )
    trust = document(
        [
            {
                "Sid": "SelectedDeploymentIdentityOnly",
                "Effect": "Allow",
                "Principal": {"AWS": {"Ref": "DeploymentPrincipalArn"}},
                "Action": "sts:AssumeRole",
                "Condition": {"ArnEquals": {"aws:PrincipalArn": {"Ref": "DeploymentPrincipalArn"}}},
            }
        ]
    )
    # Bootstrap/foundation provisioning belongs to the reviewed, one-time owner setup.
    # The normal deployment identity cannot change its own policies or bootstrap roles.
    build = compact(build)
    runtime = compact(runtime)
    for name, policy in (("runtime", runtime), ("build", build)):
        if len(json.dumps(policy, separators=(",", ":"))) > 6144:
            raise ValueError(f"{name} exceeds the IAM managed-policy size limit")
    return {"runtime-boundary": runtime, "build-policy": build, "deployment-trust.fragment": trust}


def identity_template(account, prepared):
    """One-time owner-managed identity stack; the build identity cannot update it."""
    boundary = f"arn:aws:iam::{account}:policy/RevertGuardBuildPolicy"
    policies_to_create = {
        "RuntimeBoundary": ("RevertGuardRuntimeBoundary", "runtime-boundary"),
        "BuildPolicy": ("RevertGuardBuildPolicy", "build-policy"),
    }
    resources = {
        logical_id: {
            "Type": "AWS::IAM::ManagedPolicy",
            "DeletionPolicy": "Retain",
            "UpdateReplacePolicy": "Retain",
            "Properties": {"ManagedPolicyName": name, "PolicyDocument": prepared[key]},
        }
        for logical_id, (name, key) in policies_to_create.items()
    }
    resources["DeploymentRole"] = {
        "Type": "AWS::IAM::Role",
        "DeletionPolicy": "Retain",
        "UpdateReplacePolicy": "Retain",
        "DependsOn": ["RuntimeBoundary", "BuildPolicy"],
        "Properties": {
            "RoleName": "RevertGuardDeployment",
            "Path": "/revertguard/deployment/",
            "MaxSessionDuration": 3600,
            "AssumeRolePolicyDocument": prepared["deployment-trust.fragment"],
            "PermissionsBoundary": boundary,
            "ManagedPolicyArns": [boundary],
        },
    }
    # Native runtimes require this account-wide AWS-managed identity role.
    # Provision it in owner setup so the bounded application builder never
    # needs permission to create or modify service-linked roles.
    resources["AgentCoreRuntimeIdentity"] = {
        "Type": "AWS::IAM::ServiceLinkedRole",
        "DeletionPolicy": "Retain",
        "UpdateReplacePolicy": "Retain",
        "Properties": {
            "AWSServiceName": "runtime-identity.bedrock-agentcore.amazonaws.com",
            "Description": "AgentCore Runtime workload identity service role; owner setup",
        },
    }
    return {
        "AWSTemplateFormatVersion": "2010-09-09",
        "Description": "Reviewed RevertGuard restricted identity; owner setup only, not deployed",
        "Parameters": {
            "DeploymentPrincipalArn": {
                "Type": "String",
                "AllowedPattern": f"arn:aws:iam::{account}:(user|role)/[A-Za-z0-9_+=,.@/-]+",
                "Description": "Existing non-root IAM user or role ARN controlled by the owner.",
            }
        },
        "Resources": resources,
    }


def foundation_template():
    """Create only the two IDs that cannot safely be authorized through inherited tags."""
    return {
        "AWSTemplateFormatVersion": "2010-09-09",
        "Description": "RevertGuard HTTP API and S3 origin control; no routes or public bucket",
        "Resources": {
            "HttpApi": {
                "Type": "AWS::ApiGatewayV2::Api",
                "DeletionPolicy": "Retain",
                "UpdateReplacePolicy": "Retain",
                "Properties": {
                    "Name": "RevertGuardDev",
                    "ProtocolType": "HTTP",
                    "Tags": {"project": "revertguard", "environment": "hackathon-dev"},
                },
            },
            "OriginAccessControl": {
                "Type": "AWS::CloudFront::OriginAccessControl",
                "DeletionPolicy": "Retain",
                "UpdateReplacePolicy": "Retain",
                "Properties": {
                    "OriginAccessControlConfig": {
                        "Name": "RevertGuardDev-Website",
                        "OriginAccessControlOriginType": "s3",
                        "SigningBehavior": "always",
                        "SigningProtocol": "sigv4",
                    }
                },
            },
        },
        "Outputs": {
            "HttpApiId": {"Value": {"Ref": "HttpApi"}},
            "OriginAccessControlId": {"Value": {"Ref": "OriginAccessControl"}},
        },
    }


def restrict_bootstrap(source, account):
    """Harden the installed CDK template without ever provisioning it."""
    template = copy.deepcopy(source)
    boundary = f"arn:aws:iam::{account}:policy/RevertGuardBuildPolicy"
    parameters = template["Parameters"]
    fixed = {
        "Qualifier": QUALIFIER,
        "TrustedAccounts": "",
        "TrustedAccountsForLookup": "",
        "CloudFormationExecutionPolicies": boundary,
        "InputPermissionsBoundary": "RevertGuardBuildPolicy",
        "UseExamplePermissionsBoundary": "false",
        "ApplyPermissionsBoundaryToAllRoles": "true",
        "FileAssetsBucketKmsKeyId": "AWS_MANAGED_KEY",
        "PublicAccessBlockConfiguration": "true",
    }
    for key, value in fixed.items():
        if key not in parameters:
            raise ValueError(f"CDK bootstrap schema changed: missing {key}")
        parameters[key]["Default"] = value
        parameters[key]["AllowedValues"] = [value]
    parameters["BootstrapVariant"]["Default"] = "RevertGuard restricted bootstrap v1"
    roles = [r for r in template["Resources"].values() if r["Type"] == "AWS::IAM::Role"]
    if len(roles) != 5:
        raise ValueError("CDK bootstrap role set changed; review the new template")
    for role in roles:
        role["Properties"]["PermissionsBoundary"] = boundary
        role["Properties"]["MaxSessionDuration"] = 3600
    template["Resources"]["CloudFormationExecutionRole"]["Properties"]["ManagedPolicyArns"] = [
        boundary
    ]
    template["Resources"].pop("CdkBoostrapPermissionsBoundaryPolicy", None)
    # Assets use S3-managed encryption, avoiding unrelated aws/s3 KMS permissions.
    template["Resources"]["StagingBucket"]["Properties"]["BucketEncryption"] = {
        "ServerSideEncryptionConfiguration": [
            {"ServerSideEncryptionByDefault": {"SSEAlgorithm": "AES256"}}
        ]
    }
    template["Outputs"]["FileAssetKeyArn"]["Value"] = "S3_MANAGED_AES256"
    if "AdministratorAccess" in json.dumps(template):
        raise ValueError("AdministratorAccess fallback remains in bootstrap template")
    return template


def parse_bootstrap_template(source: str) -> dict:
    """Accept the installed CLI's known banner, never search past arbitrary output."""
    source = re.sub(r"\x1b\[[0-9;]*m", "", source)
    if source.startswith("AI agent detected\n"):
        source = source.removeprefix("AI agent detected\n")
    try:
        template = yaml.safe_load(source)
    except yaml.YAMLError as error:
        raise ValueError("Unrecognized CDK bootstrap template output; review the CLI") from error
    if (
        not isinstance(template, dict)
        or not isinstance(template.get("Description"), str)
        or not all(
            isinstance(template.get(key), dict) for key in ("Parameters", "Resources", "Outputs")
        )
        or not template["Resources"]
    ):
        raise ValueError("Unrecognized CDK bootstrap template schema; review the CLI")
    return template


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--account", required=True)
    parser.add_argument("--api-id")
    parser.add_argument("--oac-id")
    parser.add_argument("--output", default=".cloud-build/restricted-iam")
    parser.add_argument("--bootstrap-source", type=Path)
    args = parser.parse_args()
    result = policies(args.account, args.api_id, args.oac_id)
    root = Path(__file__).resolve().parents[1]
    if args.bootstrap_source:
        source = args.bootstrap_source.read_text()
    else:
        source = subprocess.run(
            [
                str(root / "node_modules/.bin/cdk"),
                "bootstrap",
                "--show-template",
                "--telemetry=false",
                "--notices=false",
            ],
            cwd=root,
            env={**os.environ, "CDK_DISABLE_VERSION_CHECK": "true"},
            check=True,
            capture_output=True,
            text=True,
            timeout=30,
        ).stdout
    bootstrap = restrict_bootstrap(parse_bootstrap_template(source), args.account)
    manifest = {
        "account": args.account,
        "region": REGION,
        "qualifier": QUALIFIER,
        "status": "BOUND_FOR_REVIEW"
        if args.api_id and args.oac_id
        else "UNBOUND_DO_NOT_DEPLOY_APP",
        "http_api_id": args.api_id,
        "origin_access_control_id": args.oac_id,
        "applied_to_aws": False,
        "cloud_verified": False,
        "bootstrap_source_sha256": hashlib.sha256(source.encode()).hexdigest(),
        "managed_policy_characters": {
            name: len(json.dumps(policy, separators=(",", ":")))
            for name, policy in result.items()
            if name in ("runtime-boundary", "build-policy")
        },
    }
    result.update(
        {
            "identity.template": identity_template(args.account, result),
            "foundation.template": foundation_template(),
            "bootstrap.template": bootstrap,
            "manifest": manifest,
        }
    )
    path = Path(args.output)
    path.mkdir(parents=True, exist_ok=True)
    # Remove the superseded, unusable root-only trust fragment generated during planning.
    (path / "owner-trust.json").unlink(missing_ok=True)
    for name, data in result.items():
        (path / f"{name}.json").write_text(json.dumps(data, indent=2) + "\n")
    print(f"Prepared {len(result)} IAM documents in {path}. No AWS changes were made.")
    if not args.api_id or not args.oac_id:
        print("UNBOUND: application deployment remains blocked until foundation IDs are bound.")


if __name__ == "__main__":
    main()
