"""Local checks of generated IAM documents, not live resource authorization tests."""

import json
import os
import subprocess
from fnmatch import fnmatchcase
from pathlib import Path

import pytest

from infra.iam_policies import (
    foundation_template,
    identity_template,
    parse_bootstrap_template,
    policies,
    restrict_bootstrap,
)

ACCOUNT = "123456789012"
ROOT = Path(__file__).resolve().parents[3]


def sequence(value):
    return value if isinstance(value, list) else [value]


def allows_action(policy, action):
    return [
        s
        for s in policy["Statement"]
        if s["Effect"] == "Allow"
        and any(fnmatchcase(action.lower(), pattern.lower()) for pattern in sequence(s["Action"]))
    ]


@pytest.fixture(scope="module")
def bootstrap_source():
    result = subprocess.run(
        [str(ROOT / "node_modules/.bin/cdk"), "bootstrap", "--show-template"],
        cwd=ROOT,
        env={**os.environ, "CDK_DISABLE_VERSION_CHECK": "true"},
        check=True,
        capture_output=True,
        text=True,
        timeout=30,
    )
    return parse_bootstrap_template(result.stdout)


@pytest.mark.parametrize(
    "banner", ["", "AI agent detected\n", "\x1b[33mAI agent detected\x1b[0m\n"]
)
def test_bootstrap_parser_accepts_only_known_cli_banner(banner):
    source = (
        "Description: Bootstrap\nParameters: {}\n"
        "Resources: {Bucket: {Type: AWS::S3::Bucket}}\nOutputs: {}\n"
    )
    assert parse_bootstrap_template(banner + source)["Description"] == "Bootstrap"


@pytest.mark.parametrize(
    "source",
    [
        "Unexpected notice\nDescription: Bootstrap\n",
        "AI agent detected\nAI agent detected\nDescription: Bootstrap\n",
        "Resources: []\nParameters: {}\nOutputs: {}\n",
        "Resources: {}\nParameters: {}\nOutputs: {}\n",
        "null",
    ],
)
def test_bootstrap_parser_fails_closed_on_unknown_output_or_schema(source):
    with pytest.raises(ValueError, match="bootstrap template"):
        parse_bootstrap_template(source)


def test_managed_policies_fit_aws_quota_even_with_long_resource_ids():
    for policy in policies(ACCOUNT, "a" * 30, "A" * 30).values():
        assert len(json.dumps(policy, separators=(",", ":"))) <= 6144


@pytest.mark.parametrize(
    "account,api,oac",
    [
        ("*", None, None),
        ("123", None, None),
        (ACCOUNT, "*", None),
        (ACCOUNT, "abc/routes/*", None),
        (ACCOUNT, None, "E1*"),
    ],
)
def test_policy_generator_rejects_wildcard_and_malformed_bindings(account, api, oac):
    with pytest.raises(ValueError):
        policies(account, api, oac)


def test_role_creation_and_boundary_changes_require_exact_runtime_boundary():
    policy = policies(ACCOUNT)["build-policy"]
    for action in ("iam:CreateRole", "iam:PutRolePermissionsBoundary"):
        statements = allows_action(policy, action)
        assert len(statements) == 1
        assert statements[0]["Resource"] == f"arn:aws:iam::{ACCOUNT}:role/revertguard/runtime/*"
        assert statements[0]["Condition"]["StringEquals"]["iam:PermissionsBoundary"] == (
            f"arn:aws:iam::{ACCOUNT}:policy/RevertGuardRuntimeBoundary"
        )
    assert not allows_action(policy, "iam:CreatePolicyVersion")
    assert not allows_action(policy, "iam:DeletePolicy")
    assert not allows_action(policy, "iam:DeleteRolePermissionsBoundary")
    for statement in allows_action(policy, "iam:PutRolePolicy"):
        assert "/revertguard/runtime/" in statement["Resource"]


def test_create_tagging_is_limited_to_reviewed_services_account_region_and_project():
    candidates = allows_action(policies(ACCOUNT)["build-policy"], "bedrock-agentcore:TagResource")
    tagged_create = [
        s
        for s in candidates
        if s.get("Resource")
        == [
            f"arn:aws:bedrock-agentcore:us-east-1:{ACCOUNT}:*",
            f"arn:aws:cloudfront::{ACCOUNT}:*",
            f"arn:aws:lambda:us-east-1:{ACCOUNT}:event-source-mapping:*",
        ]
    ]
    assert len(tagged_create) == 1
    assert tagged_create[0]["Action"] == [
        "bedrock-agentcore:TagResource",
        "cloudfront:TagResource",
        "lambda:TagResource",
    ]
    assert tagged_create[0]["Condition"] == {
        "StringEquals": {"aws:RequestTag/project": "revertguard"},
        "StringEqualsIfExists": {"aws:ResourceTag/project": "revertguard"},
    }


def test_cloudfront_function_creation_requires_project_tags_and_region():
    candidates = allows_action(policies(ACCOUNT)["build-policy"], "cloudfront:CreateFunction")
    creates = [s for s in candidates if s["Resource"] == "*"]
    assert len(creates) == 1
    assert creates[0]["Condition"]["StringEquals"] == {
        "aws:RequestTag/project": "revertguard",
        "aws:RequestedRegion": "us-east-1",
    }


def test_builder_cannot_extend_runtime_role_session_duration():
    assert not allows_action(policies(ACCOUNT)["build-policy"], "iam:UpdateRole")


def test_resource_arn_services_are_fully_qualified():
    for policy in policies(ACCOUNT, "abc123def", "E1ABCDEFGH").values():
        for item in policy["Statement"]:
            for resource in sequence(item.get("Resource", [])):
                if resource.startswith("arn:"):
                    service = resource.split(":", 5)[2]
                    assert service and not any(c in service for c in "*?[]")


def test_builder_omits_nonexistent_directory_read_action():
    assert "bedrock-agentcore:GetWorkloadIdentityDirectory" not in json.dumps(
        policies(ACCOUNT)["build-policy"]
    )


def test_application_builder_cannot_update_owner_setup_stacks():
    statements = allows_action(policies(ACCOUNT)["build-policy"], "cloudformation:UpdateStack")
    resources = [r for s in statements for r in sequence(s["Resource"])]
    assert f"arn:aws:cloudformation:us-east-1:{ACCOUNT}:stack/RevertGuardDev/*" in resources
    assert not any(
        "stack/RevertGuardIdentity/" in r
        or "stack/RevertGuardFoundation/" in r
        or "stack/RevertGuardToolkit/" in r
        for r in resources
    )


def test_pass_role_is_limited_to_runtime_services_and_exact_formation_role():
    statements = allows_action(policies(ACCOUNT)["build-policy"], "iam:PassRole")
    assert len(statements) == 2
    resources = [resource for s in statements for resource in sequence(s["Resource"])]
    assert "*" not in resources
    assert all(
        "/revertguard/runtime/" in r or "/cdk-revertgrd-cfn-exec-role-" in r for r in resources
    )
    services = [
        service
        for s in statements
        for service in sequence(s["Condition"]["StringEquals"]["iam:PassedToService"])
    ]
    assert sorted(services) == [
        "bedrock-agentcore.amazonaws.com",
        "cloudformation.amazonaws.com",
        "lambda.amazonaws.com",
    ]


def test_unbound_policy_does_not_grant_api_or_origin_control_mutation():
    policy = policies(ACCOUNT)["build-policy"]
    assert not allows_action(policy, "apigateway:POST")
    assert not allows_action(policy, "apigateway:DELETE")
    assert all(
        "*" not in sequence(s["Resource"])
        for s in allows_action(policy, "cloudfront:CreateOriginAccessControl")
    )
    assert not any(
        "origin-access-control/" in json.dumps(s)
        for s in allows_action(policy, "cloudfront:UpdateOriginAccessControl")
    )


def test_api_permissions_use_exact_bound_id_instead_of_tag_inheritance():
    policy = policies(ACCOUNT, "abc123def", "E1ABCDEFGH")["build-policy"]
    statements = allows_action(policy, "apigateway:POST")
    assert len(statements) == 1
    assert statements[0]["Resource"] == [
        "arn:aws:apigateway:us-east-1::/apis/abc123def",
        "arn:aws:apigateway:us-east-1::/apis/abc123def/*",
    ]
    assert "apigateway:ResourceTag" not in json.dumps(statements)


@pytest.mark.parametrize("action", ["apigateway:TagResource", "apigateway:UntagResource"])
def test_stage_tagging_uses_only_the_exact_api_binding(action):
    assert not allows_action(policies(ACCOUNT)["build-policy"], action)
    statements = allows_action(policies(ACCOUNT, "abc123def")["build-policy"], action)
    assert len(statements) == 1
    assert statements[0]["Resource"] == [
        "arn:aws:apigateway:us-east-1::/apis/abc123def",
        "arn:aws:apigateway:us-east-1::/apis/abc123def/*",
    ]


def test_runtime_boundary_can_update_aliases_only_on_the_dedicated_development_function():
    statements = allows_action(policies(ACCOUNT)["runtime-boundary"], "lambda:UpdateAlias")
    assert len(statements) == 1
    assert statements[0]["Resource"] == (
        f"arn:aws:lambda:us-east-1:{ACCOUNT}:function:revertguard-checkout-dev"
    )


def test_gateway_boundary_allows_only_project_policy_reads_and_evaluation():
    boundary = policies(ACCOUNT)["runtime-boundary"]
    engine = f"arn:aws:bedrock-agentcore:us-east-1:{ACCOUNT}:policy-engine/RevertGuardRules*"
    gateway = f"arn:aws:bedrock-agentcore:us-east-1:{ACCOUNT}:gateway/revertguard-tools-*"
    assert allows_action(boundary, "bedrock-agentcore:GetPolicyEngine")[0]["Resource"] == engine
    for action in (
        "bedrock-agentcore:AuthorizeAction",
        "bedrock-agentcore:PartiallyAuthorizeActions",
    ):
        assert allows_action(boundary, action)[0]["Resource"] == [engine, gateway]
    for action in ("CreatePolicy", "UpdatePolicy", "DeletePolicy", "UpdatePolicyEngine"):
        assert not allows_action(boundary, f"bedrock-agentcore:{action}")


def test_log_group_discovery_is_global_metadata_scoped_to_the_deployment_region():
    for name in ("build-policy", "runtime-boundary"):
        candidates = allows_action(policies(ACCOUNT)[name], "logs:DescribeLogGroups")
        metadata = [s for s in candidates if s["Resource"] == "*"]
        assert len(metadata) == 1
        assert metadata[0]["Condition"]["StringEquals"]["aws:RequestedRegion"] == "us-east-1"
    runtime = policies(ACCOUNT)["runtime-boundary"]
    for action in ("logs:FilterLogEvents", "logs:PutLogEvents"):
        assert all(s["Resource"] != "*" for s in allows_action(runtime, action))


def test_gateway_identity_lifecycle_is_scoped_to_the_project_account_region_and_name():
    build = policies(ACCOUNT)["build-policy"]
    prefix = (
        f"arn:aws:bedrock-agentcore:us-east-1:{ACCOUNT}:"
        "workload-identity-directory/default/workload-identity/"
    )
    for action in (
        "CreateWorkloadIdentity",
        "GetWorkloadIdentity",
        "UpdateWorkloadIdentity",
        "DeleteWorkloadIdentity",
    ):
        resources = [
            r
            for s in allows_action(build, f"bedrock-agentcore:{action}")
            for r in sequence(s["Resource"])
        ]
        assert any(fnmatchcase(prefix + "revertguard-tools-example", r) for r in resources)
        for foreign in (
            prefix + "production-tools-example",
            (prefix + "revertguard-tools-example").replace(ACCOUNT, "999999999999"),
            (prefix + "revertguard-tools-example").replace("us-east-1", "eu-west-1"),
        ):
            assert not any(fnmatchcase(foreign, r) for r in resources)


def test_identity_parent_grant_is_limited_to_child_lifecycle_without_directory_management():
    build = policies(ACCOUNT)["build-policy"]
    directory = f"arn:aws:bedrock-agentcore:us-east-1:{ACCOUNT}:workload-identity-directory/default"
    grants = [s for s in build["Statement"] if directory in sequence(s["Resource"])]
    assert len(grants) == 1
    assert sequence(grants[0]["Action"]) == ["bedrock-agentcore:*WorkloadIdentity"]
    for action in ("Create", "Get", "Update", "Delete"):
        assert grants[0] in allows_action(build, f"bedrock-agentcore:{action}WorkloadIdentity")
        assert grants[0] not in allows_action(
            build, f"bedrock-agentcore:{action}WorkloadIdentityDirectory"
        )


def test_builder_stack_discovery_remains_scoped_to_the_application_stack():
    build = policies(ACCOUNT)["build-policy"]
    for action in (
        "cloudformation:DescribeType",
        "cloudformation:ListExports",
        "cloudformation:ListStacks",
        "cloudformation:GetTemplateSummary",
    ):
        assert all(s["Resource"] != "*" for s in allows_action(build, action))


def test_mapping_lifecycle_requires_the_trusted_project_function_arn():
    build = policies(ACCOUNT)["build-policy"]
    for action in ("Create", "Get", "Update", "Delete"):
        scopes = [
            s
            for s in allows_action(build, f"lambda:{action}EventSourceMapping")
            if s["Resource"] == "*" and "ArnLike" in s.get("Condition", {})
        ]
        assert len(scopes) == 1
        assert scopes[0]["Condition"]["ArnLike"]["lambda:FunctionArn"] == [
            f"arn:aws:lambda:us-east-1:{ACCOUNT}:function:RevertGuardDev*",
            f"arn:aws:lambda:us-east-1:{ACCOUNT}:function:revertguard-checkout-dev*",
        ]


def test_missing_mapping_polling_adds_only_a_regional_read_grant():
    build = policies(ACCOUNT)["build-policy"]
    for action in ("Create", "Get", "Update", "Delete"):
        discovery = [
            s
            for s in allows_action(build, f"lambda:{action}EventSourceMapping")
            if s["Resource"] == "*" and "ArnLike" not in s.get("Condition", {})
        ]
        assert len(discovery) == (1 if action == "Get" else 0)
        for grant in discovery:
            assert grant["Condition"] == {"StringEquals": {"aws:RequestedRegion": "us-east-1"}}


def test_default_runtime_endpoint_creation_keeps_project_request_tag_and_region():
    import botocore.session

    operations = (
        botocore.session.get_session()
        .get_service_model("bedrock-agentcore-control")
        .operation_names
    )
    assert {op for op in operations if fnmatchcase(op, "CreateAgentRuntime*")} == {
        "CreateAgentRuntime",
        "CreateAgentRuntimeEndpoint",
    }
    build = policies(ACCOUNT)["build-policy"]
    for action in ("CreateAgentRuntime", "CreateAgentRuntimeEndpoint"):
        grant = [
            s for s in allows_action(build, f"bedrock-agentcore:{action}") if s["Resource"] == "*"
        ]
        assert len(grant) == 1
        assert grant[0]["Condition"] == {
            "StringEquals": {
                "aws:RequestTag/project": "revertguard",
                "aws:RequestedRegion": "us-east-1",
            }
        }
    for action in (
        "InvokeAgentRuntime",
        "DeleteAgentRuntimeEndpoint",
        "UpdateAgentRuntimeEndpoint",
    ):
        assert all(
            s["Resource"] != "*" for s in allows_action(build, f"bedrock-agentcore:{action}")
        )


def test_compact_role_tag_action_matches_only_tag_and_untag_in_installed_sdk():
    import botocore.session

    operations = botocore.session.get_session().get_service_model("iam").operation_names
    assert {op for op in operations if fnmatchcase(op.lower(), "*tagrole")} == {
        "TagRole",
        "UntagRole",
    }


def test_mapping_tag_creation_requires_project_and_rejects_foreign_ownership():
    build = policies(ACCOUNT)["build-policy"]
    mapping = f"arn:aws:lambda:us-east-1:{ACCOUNT}:event-source-mapping:example"
    grants = [
        s
        for s in allows_action(build, "lambda:TagResource")
        if any(fnmatchcase(mapping, r) for r in sequence(s["Resource"]))
    ]
    create = [s for s in grants if "aws:RequestTag/project" in s["Condition"]["StringEquals"]]
    assert len(create) == 1
    assert create[0]["Condition"]["StringEquals"]["aws:RequestTag/project"] == "revertguard"
    assert (
        create[0]["Condition"]["StringEqualsIfExists"]["aws:ResourceTag/project"] == "revertguard"
    )


def test_mapping_tag_management_uses_ownership_without_unsupported_function_context():
    build = policies(ACCOUNT)["build-policy"]
    mapping = f"arn:aws:lambda:us-east-1:{ACCOUNT}:event-source-mapping:example"
    for action in ("lambda:TagResource", "lambda:UntagResource", "lambda:ListTags"):
        grants = [
            s
            for s in allows_action(build, action)
            if any(fnmatchcase(mapping, r) for r in sequence(s["Resource"]))
        ]
        assert grants
        assert all("lambda:FunctionArn" not in json.dumps(s.get("Condition", {})) for s in grants)
        owned = [s for s in grants if "aws:ResourceTag/project" in s["Condition"]["StringEquals"]]
        assert len(owned) == 1
        assert owned[0]["Condition"]["StringEquals"]["aws:ResourceTag/project"] == "revertguard"
        assert (
            owned[0]["Condition"]["StringEqualsIfExists"]["aws:RequestTag/project"] == "revertguard"
        )


def test_no_unrestricted_allow_or_administrator_attachment_in_generated_documents():
    for policy in policies(ACCOUNT, "abc123def", "E1ABCDEFGH").values():
        assert "AdministratorAccess" not in json.dumps(policy)
        for statement in policy["Statement"]:
            assert not (
                statement["Effect"] == "Allow"
                and statement.get("Action") == "*"
                and statement.get("Resource") == "*"
            )


def test_identity_requires_exact_non_root_principal_one_hour_limit_and_build_boundary():
    prepared = policies(ACCOUNT)
    template = identity_template(ACCOUNT, prepared)
    role = template["Resources"]["DeploymentRole"]["Properties"]
    assert role["MaxSessionDuration"] == 3600
    assert role["Path"] == "/revertguard/deployment/"
    assert role["ManagedPolicyArns"] == [role["PermissionsBoundary"]]
    trust = role["AssumeRolePolicyDocument"]["Statement"][0]
    assert trust["Principal"]["AWS"] == {"Ref": "DeploymentPrincipalArn"}
    assert trust["Condition"]["ArnEquals"]["aws:PrincipalArn"] == trust["Principal"]["AWS"]
    parameter = template["Parameters"]["DeploymentPrincipalArn"]
    assert "Default" not in parameter
    assert ":root" not in parameter["AllowedPattern"]


def test_owner_setup_creates_only_the_required_native_runtime_service_linked_role():
    prepared = policies(ACCOUNT)
    template = identity_template(ACCOUNT, prepared)
    linked = [
        r for r in template["Resources"].values() if r["Type"] == "AWS::IAM::ServiceLinkedRole"
    ]
    assert len(linked) == 1
    assert linked[0]["Properties"]["AWSServiceName"] == (
        "runtime-identity.bedrock-agentcore.amazonaws.com"
    )
    assert "CustomSuffix" not in linked[0]["Properties"]
    assert linked[0]["DeletionPolicy"] == linked[0]["UpdateReplacePolicy"] == "Retain"
    for policy in (prepared["build-policy"], prepared["runtime-boundary"]):
        assert not allows_action(policy, "iam:CreateServiceLinkedRole")
        assert not allows_action(policy, "iam:DeleteServiceLinkedRole")


def test_bootstrap_has_no_admin_fallback_and_all_five_roles_are_bounded(bootstrap_source):
    template = restrict_bootstrap(bootstrap_source, ACCOUNT)
    assert "AdministratorAccess" not in json.dumps(template)
    assert template["Parameters"]["Qualifier"]["AllowedValues"] == ["revertgrd"]
    roles = [
        r["Properties"] for r in template["Resources"].values() if r["Type"] == "AWS::IAM::Role"
    ]
    assert len(roles) == 5
    for role in roles:
        assert (
            role["PermissionsBoundary"] == f"arn:aws:iam::{ACCOUNT}:policy/RevertGuardBuildPolicy"
        )
    execution = template["Resources"]["CloudFormationExecutionRole"]["Properties"]
    assert execution["ManagedPolicyArns"] == [execution["PermissionsBoundary"]]
    assert template["Resources"]["StagingBucket"]["Properties"]["BucketEncryption"] == {
        "ServerSideEncryptionConfiguration": [
            {"ServerSideEncryptionByDefault": {"SSEAlgorithm": "AES256"}}
        ]
    }
    for name in ("TrustedAccounts", "TrustedAccountsForLookup"):
        assert template["Parameters"][name]["AllowedValues"] == [""]
    assert "AdministratorAccess" in json.dumps(bootstrap_source)


def test_bootstrap_schema_drift_requires_review(bootstrap_source):
    bootstrap_source = json.loads(json.dumps(bootstrap_source))
    bootstrap_source["Resources"]["UnexpectedRole"] = {"Type": "AWS::IAM::Role", "Properties": {}}
    with pytest.raises(ValueError, match="role set changed"):
        restrict_bootstrap(bootstrap_source, ACCOUNT)


def test_foundation_creates_only_http_api_and_private_s3_origin_control():
    template = foundation_template()
    resources = template["Resources"]
    assert sorted(r["Type"] for r in resources.values()) == [
        "AWS::ApiGatewayV2::Api",
        "AWS::CloudFront::OriginAccessControl",
    ]
    assert resources["HttpApi"]["Properties"]["Tags"]["project"] == "revertguard"
    assert (
        resources["OriginAccessControl"]["Properties"]["OriginAccessControlConfig"][
            "SigningBehavior"
        ]
        == "always"
    )
