# Restricted deployment setup — all three setup stacks verified

> Public source note: historical account identifiers, operator identity and personal paths below use placeholders. Original private verification records remain in ignored build artifacts.

**23 November application update:** the user asked the agent to deploy the reviewed
application. It uploaded assets but failed during creation, ending in ROLLBACK_FAILED
on checkout-role cleanup. The original three owner setup stacks remain in place.
Approved failed-stack cleanup is now complete, preserving the key and empty pool.
The owner applied recovery-v2; the subsequent CloudFront update rolled back because
its service wildcard was invalid. The corrected cloudfront-v4 file passed AWS
validation and 82 permission simulations, and the owner applied it manually at
13:59 IST. Exact live contents and deployment trust are verified. See
[Deployment recovery](AWS-DEPLOYMENT-RECOVERY.md).

**Owner preference: keep setup manual.** The user selected this after verifying the
operator CLI login. The owner will apply the identity, foundation and restricted
bootstrap stacks. The agent may prepare local files and perform read-only verification;
it must not apply these owner setup changes without a later explicit instruction.

Prepared for account **123456789012**, region **us-east-1**. The owner manually created
`RevertGuardIdentity`; AWS reports **CREATE_COMPLETE**. Its two policies and bounded
deployment role were verified against the original prepared files. The owner also
created `RevertGuardFoundation`; its HTTP API and origin access control were verified.
The owner also applied the identity-policy update bound to those exact resource IDs;
AWS reports **UPDATE_COMPLETE**. Live policy contents and actual read access through
the deployment role were verified. The owner has now also created
`RevertGuardToolkit`; AWS reports **CREATE_COMPLETE**. Its exact template, parameter
defaults, five bounded roles and private bootstrap assets were verified with read-only
calls. Application deployment remains pending and will stay manual. The concrete
[application deployment review](AWS-APPLICATION-REVIEW.md) is ready.
No paid model has been invoked.
`operator@example.invalid` is the approved budget-alert and future
application invitation address; neither notification has been sent.

Operator login update: the owner created `revertguard-operator`, assigned passkey MFA,
and completed its initial password change and console sign-in. Browser login for the
`revertguard-operator` CLI profile now succeeds. Both the CLI and Python SDK verified
the exact ARN `arn:aws:iam::123456789012:user/revertguard-operator` using read-only STS.
The owner then created the deployment role using that exact principal. Read-only IAM
checks verified its trust, boundary, one-hour session limit, policy contents and absence
of extra policies. STS confirmed that `revertguard-deploy` can assume the role.
The read-only preflight also passed Nova availability, the US inference profile and
native harness resource metadata checks; it invoked no model. The exact principal
parameter is in `.cloud-build/restricted-iam/identity.parameters.json`, and live identity
verification is recorded in `identity-verification.json` in the same directory.

The administrator proposal is superseded. Automatic approval review rejected its
creation command before execution because it would grant persistent account-wide
administrator access. The administrator provisioning script was removed. The default
CDK bootstrap also grants administrator execution permissions; do not use it.

## Review package

Generate the files locally, without AWS credentials:

```sh
npm run cloud:iam:prepare -- --account 123456789012
```

The generator reads the installed CDK bootstrap template, fixes its qualifier to
`revertgrd`, removes the administrator fallback, and requires the build boundary on
all five bootstrap roles. Both managed policies must fit AWS's 6,144-character limit.
Account-specific files are generated under `.cloud-build/restricted-iam/` and ignored
by Git:

| File | Purpose |
| --- | --- |
| `build-policy.json` | Project deployment permissions and deployment/bootstrap boundary |
| `runtime-boundary.json` | Maximum application and CDK helper-role permissions |
| `deployment-trust.fragment.json` | CloudFormation fragment requiring a selected non-root principal |
| `identity.template.json` | Owner-managed policies and bounded deployment role |
| `identity.bound.template.json` | Refreshed identity template with verified resource IDs; manually applied and verified |
| `foundation.template.json` | HTTP API without routes and S3 origin access control |
| `bootstrap.template.json` | Hardened bootstrap with no administrator fallback |
| `manifest.json` | Account, region, source hash, policy sizes and binding status |

The trust fragment contains CloudFormation references; it is not a standalone policy
to paste into IAM. `simulation.json` separately records read-only AWS IAM simulation.

## Permission scope

- Deployment manages named `RevertGuardDev*` resources, `revertguard-checkout-dev*`,
  project bootstrap assets and project-tagged KMS, Cognito, Guardrails and CloudFront
  resources. Tagged creation requires `project=revertguard` and `us-east-1`.
- Application roles must use `/revertguard/runtime/` and the exact
  `RevertGuardRuntimeBoundary`. A CDK aspect includes nested asset-provider roles.
- `PassRole` allows the runtime path only to Lambda or AgentCore, and the exact
  project CloudFormation execution role only to CloudFormation.
- All five bootstrap roles and `RevertGuardDeployment` have `RevertGuardBuildPolicy`
  as their boundary. The execution role receives that policy instead of
  AdministratorAccess. Sessions are limited to one hour.
- The deployer cannot create users/access keys, change its own policy or trust,
  edit bootstrap roles, remove boundaries, attach AdministratorAccess, pass an
  administrator role, provision EC2/RDS/OpenSearch, or change unrelated applications.
  It cannot delete AgentCore's shared default identity directory.
- The corrected runtime boundary permits `UpdateAlias` only on the dedicated
  `revertguard-checkout-dev` function ARN, which Lambda uses to authorize alias
  updates. Only the recovery executor receives that action. IAM does not restrict
  the alias-name request field for this operation; fixed `dev` configuration and
  the authenticated controller enforce that restriction, approval, ownership,
  expiry, action binding and revision checks. Production functions remain outside
  both the boundary and the executor identity policy.

These are project builder permissions. The deployer can replace project code and
modify project data. Boundaries limit permissions; they do not validate deployment
intent or replace application authorization.

Some AWS APIs require `Resource: "*"`: specific tagged create operations, mapping
creation constrained by project function ARNs, metadata discovery, ECR authentication
and telemetry. No generated policy grants an unrestricted `Allow Action: "*",
Resource: "*"`. Service wildcards are scoped to project ARNs or tagged resources.
S3 additionally checks the resource's account. Nova inference is limited to Nova 2 Lite
and its specified US profile.

## Why the foundation is separate

HTTP API routes, integrations and authorizers cannot safely be authorized by assuming
they inherit their parent's tags. AWS documents inheritance for V1; this project uses
V2. Origin access controls also require an exact ID.

The owner-managed foundation creates these two resources first. Their verified IDs
are bound into the build policy. Until then, the manifest says
`UNBOUND_DO_NOT_DEPLOY_APP` and API mutation is denied. The application requires
`ApprovedHttpApiId` and `ApprovedOriginAccessControlId`, without defaults, and creates
neither resource itself. The build identity receives only read access to the bound
origin control. Normal deployments cannot modify the owner-managed identity or
bootstrap roles.

The foundation is now **CREATE_COMPLETE**. Read-only checks verified its two physical
resources, API name/protocol/project tag and the origin control's name/signing settings:

- HTTP API ID: `ud1z3clctb`
- Origin access control ID: `E37ZKRLU6PY31N`

`identity.bound.template.json` is prepared for updating the existing
`RevertGuardIdentity` stack. Compared with its live original template, only the
`BuildPolicy` document changes: two statements add management of this exact API and
read access to this exact origin control. The role, trust, existing statements and
runtime boundary are unchanged. The build policy is 6,007 compact characters.

The refreshed template passed AWS CloudFormation validation, seven additional scoped
IAM simulations and all 16 local IAM document tests. The owner subsequently applied
it manually. Read-only checks verified the exact live policy contents, unchanged
runtime boundary/trust/session limit, and actual deployment-role reads of this API
and origin control. The update is **UPDATE_COMPLETE**.
Evidence is in `foundation-verification.json`, `identity.binding-change.json` and
`binding-validation.json`, with live results in `binding-live-verification.json` and
`deployment-foundation-access.json`, under `.cloud-build/restricted-iam/`.

The completed update preview modified `BuildPolicy` only, with replacement false.
The owner subsequently created **RevertGuardToolkit** with the prepared
`bootstrap.template.json`, using all prepared parameter defaults. These include:
`Qualifier=revertgrd`, `InputPermissionsBoundary=RevertGuardBuildPolicy`,
`ApplyPermissionsBoundaryToAllRoles=true` and the project build-policy ARN for
`CloudFormationExecutionPolicies`. Leave both trusted-account lists blank. All five
roles have the build boundary fixed in their properties; no administrator fallback
exists in this template. The bootstrap uses private S3-managed AES256 asset storage
and creates no extra customer-managed bootstrap key.

Live verification confirmed all five role boundaries and one-hour session limits,
the project execution policy, no attached AdministratorAccess, S3 public-access
blocking, a non-public bucket policy, AES256 encryption, versioning, immutable ECR
tags and bootstrap version **34**. The bounded deployment profile can read the SSM
version, owned S3 bucket and ECR repository. Evidence is in
`bootstrap-verification.json` in the same generated directory.

## Required non-root sign-in

The original `revertguard` browser profile is root; the verified `revertguard-operator`
profile uses the IAM user. **Root cannot assume IAM roles**,
so it cannot source the deployment profile. The earlier root-only trust would not
work and has been replaced with a required `DeploymentPrincipalArn` parameter.
It accepts an existing IAM user or role in this account, without a default; root,
STS session ARNs, other accounts and wildcard identities are rejected.

Use an existing Identity Center role if available. Otherwise create a console IAM
user privately through IAM → Users → Create user → console access, and configure
its password and MFA. Do not create access keys. Browser CLI login needs
`SignInLocalDevelopmentAccess`, which provides login permission rather than
administrator or application deployment permission.

```sh
.tools/aws login --profile revertguard-operator --region us-east-1
.tools/aws sts get-caller-identity --profile revertguard-operator
```

For Identity Center, use `configure sso` and `sso login` with that profile instead.
Verify the intended non-root identity. Supply the underlying IAM role ARN for SSO,
not the STS assumed-role session ARN. Passwords and tokens stay out of chat and files.

The verified local deployment profile is:

```ini
[profile revertguard-deploy]
role_arn = arn:aws:iam::123456789012:role/revertguard/deployment/RevertGuardDeployment
source_profile = revertguard-operator
region = us-east-1
duration_seconds = 3600
```

This AWS infrastructure identity is separate from the future Cognito application login.

## Remaining application order

These are future cloud actions, not actions performed by preparation:

1. **Completed:** selected and verified the non-root operator identity.
2. **Completed manually by the owner:** applied `identity.template.json` as
   `RevertGuardIdentity` with the selected `DeploymentPrincipalArn`. Its two policies
   and bounded role match the prepared files; actual role assumption succeeds.
3. **Completed manually by the owner:** applied `RevertGuardFoundation`. Its exact
   outputs, API project tag and origin control name/signing settings are verified.
4. **Completed manually by the owner:** updated the identity stack with
   `identity.bound.template.json`; only `BuildPolicy` changed. Live policy matching
   and actual foundation metadata access through the deployment role pass.
   The generator command for these verified bindings is:

   ```sh
   npm run cloud:iam:prepare -- --account 123456789012 --api-id ud1z3clctb --oac-id E37ZKRLU6PY31N
   ```

   These are the verified foundation outputs. Regeneration alone does not apply an IAM update.
5. **Completed manually by the owner:** applied `bootstrap.template.json` as
   `RevertGuardToolkit`. Its exact template, reviewed parameters, all five boundaries,
   execution policy, private asset storage and bootstrap version are verified.
6. **Completed read-only:** rechecked `revertguard-deploy`, metadata preflight and
   bootstrap asset reads. A fresh local build, all 15 infrastructure checks and strict
   synthesis pass. The template-only application diff shows **81 additions**, with
   no existing resources removed or modified. It created no change set or asset upload.
7. **Next, manually:** review [AWS-APPLICATION-REVIEW.md](AWS-APPLICATION-REVIEW.md)
   and deploy its prepared application assembly as `RevertGuardDev` through CDK.
   Both exact foundation IDs, the approved email and initial ten-run allowance are
   recorded in the review package. CDK handles application asset uploads; this step
   is different from uploading a setup template in the console.

Owner-managed steps 2–5 require a privileged setup session and create persistent IAM
objects despite their restricted grants. The user chose to apply these steps manually.
Preparation does not apply them or edit AWS credential files. Future
permission failures require specific reviewed adjustments, never an administrator
fallback.

## Verification limits

The full local suite passes 198 tests. Local IAM tests check policy sizes, malformed bindings, required boundaries, scoped
`PassRole`, non-root trust, protected setup roles/policies, foundation imports and
all generated roles. AWS IAM simulation checks positive and negative cases with
hypothetical identities and fictional resource IDs: **40/40 cases passed**. All three
setup templates also passed read-only AWS CloudFormation validation. These checks
change no IAM permissions and create no stacks.

Simulation does not verify actual service calls, resource policies, organization
policies, role assumption, Cognito, the harness or recovery execution. Those remain
separate cloud acceptance gates. Scoping follows the official authorization references;
the application's SDK baseline was also analyzed with IAM Policy Autopilot. Its broader
baseline was not applied.

References: [CDK bootstrap permissions](https://docs.aws.amazon.com/cdk/v2/guide/ref-cli-cmd-bootstrap.html),
[API Gateway tagging](https://docs.aws.amazon.com/apigateway/latest/developerguide/apigateway-tagging-supported-resources.html),
[root role-assumption restriction](https://docs.aws.amazon.com/IAM/latest/UserGuide/id_roles_use_switch-role-api.html),
[IAM quotas](https://docs.aws.amazon.com/IAM/latest/UserGuide/reference_iam-quotas.html),
[Lambda authorization](https://docs.aws.amazon.com/service-authorization/latest/reference/list_lambda.html),
[AgentCore authorization](https://docs.aws.amazon.com/service-authorization/latest/reference/list_bedrock-agentcore.html),
[CloudFront authorization](https://docs.aws.amazon.com/service-authorization/latest/reference/list_cloudfront.html).
