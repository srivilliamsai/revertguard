"""Synthetic policy cases; never resource provisioning instructions."""


def cases(account):
    region = "us-east-1"

    def arn(service, resource, location=region):
        return f"arn:aws:{service}:{location}:{account}:{resource}"

    runtime_role = arn("iam", "role/revertguard/runtime/RevertGuardDev-Api", "")
    boundary = arn("iam", "policy/RevertGuardRuntimeBoundary", "")
    function = arn("lambda", "function:RevertGuardDev-Api")
    dev_alias = arn("lambda", "function:revertguard-checkout-dev:dev")
    project = {"aws:ResourceTag/project": "revertguard"}
    create_tag = {"aws:RequestTag/project": "revertguard", "aws:RequestedRegion": region}

    def case(name, policy, action, resource, allowed, context=None):
        return {
            "name": name,
            "policy": policy,
            "action": action,
            "resource": resource,
            "expected": "allowed" if allowed else "denied",
            "context": context or {},
        }

    result = [
        case(
            "deny-deleting-shared-identity-directory",
            "build-policy",
            "bedrock-agentcore:DeleteWorkloadIdentityDirectory",
            arn("bedrock-agentcore", "workload-identity-directory/default"),
            False,
        ),
        case("create-project-function", "build-policy", "lambda:CreateFunction", function, True),
        case(
            "deny-other-function",
            "build-policy",
            "lambda:UpdateFunctionCode",
            arn("lambda", "function:production-checkout"),
            False,
        ),
        case("deny-ec2", "build-policy", "ec2:RunInstances", "*", False),
        case(
            "deny-other-region",
            "build-policy",
            "dynamodb:CreateTable",
            arn("dynamodb", "table/RevertGuardDev-State", "eu-west-1"),
            False,
        ),
        case(
            "create-bounded-role",
            "build-policy",
            "iam:CreateRole",
            runtime_role,
            True,
            {"iam:PermissionsBoundary": boundary},
        ),
        case("deny-unbounded-role", "build-policy", "iam:CreateRole", runtime_role, False),
        case(
            "deny-wrong-boundary",
            "build-policy",
            "iam:CreateRole",
            runtime_role,
            False,
            {"iam:PermissionsBoundary": arn("iam", "policy/OtherBoundary", "")},
        ),
        case(
            "deny-unrelated-role",
            "build-policy",
            "iam:CreateRole",
            arn("iam", "role/OtherApp", ""),
            False,
            {"iam:PermissionsBoundary": boundary},
        ),
        case(
            "deny-removing-boundary",
            "build-policy",
            "iam:DeleteRolePermissionsBoundary",
            runtime_role,
            False,
        ),
        case(
            "deny-administrator-attachment",
            "build-policy",
            "iam:AttachRolePolicy",
            runtime_role,
            False,
            {"iam:PolicyARN": "arn:aws:iam::aws:policy/AdministratorAccess"},
        ),
        case(
            "deny-editing-build-policy",
            "build-policy",
            "iam:CreatePolicyVersion",
            arn("iam", "policy/RevertGuardBuildPolicy", ""),
            False,
        ),
        case(
            "deny-editing-bootstrap-role",
            "build-policy",
            "iam:PutRolePolicy",
            arn("iam", f"role/cdk-revertgrd-deploy-role-{account}-{region}", ""),
            False,
        ),
        case(
            "deny-editing-deployment-role",
            "build-policy",
            "iam:UpdateAssumeRolePolicy",
            arn("iam", "role/revertguard/deployment/RevertGuardDeployment", ""),
            False,
        ),
        case(
            "pass-project-lambda-role",
            "build-policy",
            "iam:PassRole",
            runtime_role,
            True,
            {"iam:PassedToService": "lambda.amazonaws.com"},
        ),
        case(
            "deny-passing-admin-role",
            "build-policy",
            "iam:PassRole",
            arn("iam", "role/AccountAdministrator", ""),
            False,
            {"iam:PassedToService": "lambda.amazonaws.com"},
        ),
        case(
            "deny-passing-to-ec2",
            "build-policy",
            "iam:PassRole",
            runtime_role,
            False,
            {"iam:PassedToService": "ec2.amazonaws.com"},
        ),
        case(
            "bound-api-route",
            "build-policy",
            "apigateway:POST",
            "arn:aws:apigateway:us-east-1::/apis/abc123def/routes",
            True,
        ),
        case(
            "deny-other-api",
            "build-policy",
            "apigateway:DELETE",
            "arn:aws:apigateway:us-east-1::/apis/otherapi/routes/other",
            False,
        ),
        case(
            "bound-api-create-stage-tags",
            "build-policy",
            "apigateway:TagResource",
            "arn:aws:apigateway:us-east-1::/apis/abc123def/stages",
            True,
        ),
        case(
            "bound-api-remove-stage-tags",
            "build-policy",
            "apigateway:UntagResource",
            "arn:aws:apigateway:us-east-1::/apis/abc123def/stages/$default",
            True,
        ),
        case(
            "deny-tagging-other-api-stage",
            "build-policy",
            "apigateway:TagResource",
            "arn:aws:apigateway:us-east-1::/apis/otherapi/stages",
            False,
        ),
        case(
            "deny-creating-api",
            "build-policy",
            "apigateway:POST",
            "arn:aws:apigateway:us-east-1::/apis",
            False,
            create_tag,
        ),
        case(
            "deny-modifying-origin-control",
            "build-policy",
            "cloudfront:UpdateOriginAccessControl",
            arn("cloudfront", "origin-access-control/E1ABCDEFGH", ""),
            False,
        ),
        case("create-tagged-key", "build-policy", "kms:CreateKey", "*", True, create_tag),
        case("deny-untagged-key", "build-policy", "kms:CreateKey", "*", False),
        case(
            "deny-tagged-create-other-region",
            "build-policy",
            "kms:CreateKey",
            "*",
            False,
            create_tag | {"aws:RequestedRegion": "eu-west-1"},
        ),
        case(
            "deny-claiming-unrelated-key",
            "build-policy",
            "kms:TagResource",
            arn("kms", "key/unrelated"),
            False,
            create_tag,
        ),
        case(
            "create-project-mapping",
            "build-policy",
            "lambda:CreateEventSourceMapping",
            "*",
            True,
            {"lambda:FunctionArn": function},
        ),
        case(
            "deny-other-mapping",
            "build-policy",
            "lambda:UpdateEventSourceMapping",
            arn("lambda", "event-source-mapping:other"),
            False,
            {"lambda:FunctionArn": arn("lambda", "function:production-checkout")},
        ),
        case(
            "runtime-project-policy-engine-read",
            "runtime-boundary",
            "bedrock-agentcore:GetPolicyEngine",
            arn("bedrock-agentcore", "policy-engine/RevertGuardRules-test"),
            True,
        ),
        case(
            "runtime-project-gateway-policy-evaluation",
            "runtime-boundary",
            "bedrock-agentcore:AuthorizeAction",
            arn("bedrock-agentcore", "gateway/revertguard-tools-test"),
            True,
        ),
        case(
            "runtime-project-engine-tool-filtering",
            "runtime-boundary",
            "bedrock-agentcore:PartiallyAuthorizeActions",
            arn("bedrock-agentcore", "policy-engine/RevertGuardRules-test"),
            True,
        ),
        case(
            "runtime-deny-other-policy-engine",
            "runtime-boundary",
            "bedrock-agentcore:GetPolicyEngine",
            arn("bedrock-agentcore", "policy-engine/ProductionRules-test"),
            False,
        ),
        case(
            "runtime-deny-other-gateway-evaluation",
            "runtime-boundary",
            "bedrock-agentcore:AuthorizeAction",
            arn("bedrock-agentcore", "gateway/production-tools-test"),
            False,
        ),
        case(
            "runtime-deny-policy-changes",
            "runtime-boundary",
            "bedrock-agentcore:UpdatePolicy",
            arn("bedrock-agentcore", "policy-engine/RevertGuardRules-test/policy/test"),
            False,
        ),
        case(
            "runtime-dev-function-recovery",
            "runtime-boundary",
            "lambda:UpdateAlias",
            dev_alias.removesuffix(":dev"),
            True,
        ),
        case(
            "runtime-deny-production-function",
            "runtime-boundary",
            "lambda:UpdateAlias",
            arn("lambda", "function:revertguard-checkout-prod"),
            False,
        ),
        case(
            "runtime-deny-other-function",
            "runtime-boundary",
            "lambda:UpdateAlias",
            arn("lambda", "function:other"),
            False,
        ),
        case("runtime-deny-iam", "runtime-boundary", "iam:PutRolePolicy", runtime_role, False),
        case(
            "runtime-deny-shell",
            "runtime-boundary",
            "bedrock-agentcore:InvokeAgentRuntimeCommand",
            arn("bedrock-agentcore", "runtime/harness_RevertGuard_Investigator-test"),
            False,
        ),
        case(
            "runtime-own-state",
            "runtime-boundary",
            "dynamodb:UpdateItem",
            arn("dynamodb", "table/RevertGuardDev-State"),
            True,
        ),
        case(
            "runtime-deny-other-state",
            "runtime-boundary",
            "dynamodb:GetItem",
            arn("dynamodb", "table/CustomerProduction"),
            False,
        ),
        case(
            "runtime-nova-only",
            "runtime-boundary",
            "bedrock:InvokeModel",
            "arn:aws:bedrock:us-east-1::foundation-model/amazon.nova-2-lite-v1:0",
            True,
        ),
        case(
            "runtime-deny-other-model",
            "runtime-boundary",
            "bedrock:InvokeModel",
            "arn:aws:bedrock:us-east-1::foundation-model/anthropic.other-model-v1:0",
            False,
        ),
        case(
            "runtime-own-assets",
            "runtime-boundary",
            "s3:GetObject",
            "arn:aws:s3:::revertguarddev-runbooks/file.txt",
            True,
            {"s3:ResourceAccount": account},
        ),
        case(
            "runtime-deny-other-account-assets",
            "runtime-boundary",
            "s3:GetObject",
            "arn:aws:s3:::revertguarddev-runbooks/file.txt",
            False,
            {"s3:ResourceAccount": "999999999999"},
        ),
        case(
            "runtime-own-key",
            "runtime-boundary",
            "kms:Decrypt",
            arn("kms", "key/project-key"),
            True,
            project,
        ),
        case(
            "runtime-deny-unrelated-key",
            "runtime-boundary",
            "kms:Decrypt",
            arn("kms", "key/unrelated-key"),
            False,
        ),
    ]
    for policy in ("build-policy", "runtime-boundary"):
        for label, context, allowed in (
            ("deployment-region", {"aws:RequestedRegion": region}, True),
            ("foreign-region", {"aws:RequestedRegion": "eu-west-1"}, False),
        ):
            result.append(
                case(
                    f"{policy}-log-discovery-{label}",
                    policy,
                    "logs:DescribeLogGroups",
                    "*",
                    allowed,
                    context,
                )
            )
        for action in ("logs:FilterLogEvents", "logs:PutLogEvents"):
            result.append(
                case(
                    f"{policy}-deny-global-log-data-{action}",
                    policy,
                    action,
                    "*",
                    False,
                    {"aws:RequestedRegion": region},
                )
            )
    gateway_identity = arn(
        "bedrock-agentcore",
        "workload-identity-directory/default/workload-identity/revertguard-tools-example",
    )
    for action in (
        "CreateWorkloadIdentity",
        "GetWorkloadIdentity",
        "UpdateWorkloadIdentity",
        "DeleteWorkloadIdentity",
    ):
        for label, resource, allowed in (
            ("project", gateway_identity, True),
            (
                "other-project",
                gateway_identity.replace("revertguard-tools", "production-tools"),
                False,
            ),
            ("foreign-account", gateway_identity.replace(account, "999999999999"), False),
            ("foreign-region", gateway_identity.replace(region, "eu-west-1"), False),
        ):
            result.append(
                case(
                    f"gateway-identity-{action}-{label}",
                    "build-policy",
                    f"bedrock-agentcore:{action}",
                    resource,
                    allowed,
                )
            )
    for action in ("Create", "Get", "Update", "Delete"):
        result.append(
            case(
                f"event-mapping-identity-parent-{action}",
                "build-policy",
                f"bedrock-agentcore:{action}WorkloadIdentity",
                arn("bedrock-agentcore", "workload-identity-directory/default"),
                True,
            )
        )
    for action in ("CreateAgentRuntime", "CreateAgentRuntimeEndpoint"):
        for label, context, allowed in (
            ("project", create_tag, True),
            ("missing-tag", {"aws:RequestedRegion": region}, False),
            (
                "other-project",
                {"aws:RequestTag/project": "production", "aws:RequestedRegion": region},
                False,
            ),
            (
                "other-region",
                {"aws:RequestTag/project": "revertguard", "aws:RequestedRegion": "eu-west-1"},
                False,
            ),
        ):
            result.append(
                case(
                    f"runtime-endpoint-{action}-{label}",
                    "build-policy",
                    f"bedrock-agentcore:{action}",
                    "*"
                    if action == "CreateAgentRuntime"
                    else arn("bedrock-agentcore", "runtime/*"),
                    allowed,
                    context,
                )
            )
    for region_value, allowed in ((region, True), ("eu-west-1", False)):
        result.append(
            case(
                f"runtime-endpoint-missing-mapping-read-{region_value}",
                "build-policy",
                "lambda:GetEventSourceMapping",
                "*",
                allowed,
                {"aws:RequestedRegion": region_value},
            )
        )
        for action in ("Create", "Update", "Delete"):
            result.append(
                case(
                    f"runtime-endpoint-missing-mapping-deny-{action}-{region_value}",
                    "build-policy",
                    f"lambda:{action}EventSourceMapping",
                    "*",
                    False,
                    {"aws:RequestedRegion": region_value},
                )
            )
    for action in (
        "InvokeAgentRuntime",
        "UpdateAgentRuntimeEndpoint",
        "DeleteAgentRuntimeEndpoint",
    ):
        result.append(
            case(
                f"runtime-endpoint-deny-foreign-{action}",
                "build-policy",
                f"bedrock-agentcore:{action}",
                arn("bedrock-agentcore", "runtime/production-runtime/endpoint/DEFAULT"),
                False,
                create_tag,
            )
        )
    mapping = arn("lambda", "event-source-mapping:11111111-2222-3333-4444-555555555555")
    for action in ("Create", "Get", "Update", "Delete"):
        operation = f"lambda:{action}EventSourceMapping"
        resource = "*" if action == "Create" else mapping
        for worker in ("Investigator", "Executor", "Outbox"):
            result.append(
                case(
                    f"event-mapping-{action}-{worker}",
                    "build-policy",
                    operation,
                    resource,
                    True,
                    {"lambda:FunctionArn": arn("lambda", f"function:RevertGuardDev-{worker}")},
                )
            )
        for label, context in (
            (
                "other-function",
                {"lambda:FunctionArn": arn("lambda", "function:production-checkout")},
            ),
            (
                "foreign-region",
                {
                    "lambda:FunctionArn": arn(
                        "lambda", "function:RevertGuardDev-Outbox", "eu-west-1"
                    )
                },
            ),
            (
                "foreign-account",
                {
                    "lambda:FunctionArn": arn("lambda", "function:RevertGuardDev-Outbox").replace(
                        account, "999999999999"
                    )
                },
            ),
            ("missing-function", {}),
        ):
            # Get is deliberately a regional metadata read, including a missing
            # mapping with no FunctionArn. Mutations retain the function restriction.
            metadata_read = action == "Get"
            access_kind = "regional-read" if metadata_read else "deny"
            result.append(
                case(
                    f"event-mapping-{action}-{access_kind}-{label}",
                    "build-policy",
                    operation,
                    resource,
                    metadata_read,
                    {**context, "aws:RequestedRegion": region},
                )
            )
    for action in ("lambda:TagResource", "lambda:UntagResource", "lambda:ListTags"):
        for label, context, allowed in (
            (
                "new-project",
                {"aws:RequestTag/project": "revertguard"},
                action == "lambda:TagResource",
            ),
            ("owned-project", {"aws:ResourceTag/project": "revertguard"}, True),
            (
                "owned-project-with-request",
                {"aws:ResourceTag/project": "revertguard", "aws:RequestTag/project": "revertguard"},
                True,
            ),
            (
                "other-owner",
                {"aws:ResourceTag/project": "production", "aws:RequestTag/project": "revertguard"},
                False,
            ),
            ("missing-ownership", {}, False),
            ("wrong-request", {"aws:RequestTag/project": "production"}, False),
        ):
            result.append(
                case(
                    f"event-mapping-tags-{action}-{label}",
                    "build-policy",
                    action,
                    mapping,
                    allowed,
                    context,
                )
            )
        for label, resource in (
            ("foreign-region", mapping.replace(region, "eu-west-1")),
            ("foreign-account", mapping.replace(account, "999999999999")),
        ):
            result.append(
                case(
                    f"event-mapping-tags-{action}-{label}",
                    "build-policy",
                    action,
                    resource,
                    False,
                    {
                        "aws:RequestTag/project": "revertguard",
                        "aws:ResourceTag/project": "revertguard",
                    },
                )
            )
    result.append(
        case(
            "event-mapping-tags-deny-project-relabel",
            "build-policy",
            "lambda:TagResource",
            mapping,
            False,
            {"aws:ResourceTag/project": "revertguard", "aws:RequestTag/project": "production"},
        )
    )
    return result
