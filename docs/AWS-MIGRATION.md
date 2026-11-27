# RevertGuard AWS implementation

> Public source note: historical account identifiers, operator identity and personal paths below use placeholders. Original private verification records remain in ignored build artifacts.

**23 November deployment update:** the requested application deployment succeeded.
RevertGuardDev is UPDATE_COMPLETE and the website is available at
https://d2djp5uky1a2hf.cloudfront.net. Actual readiness checks verify the native
Harness/runtime, enforced Gateway policies, bounded roles, private assets, encrypted
logs with 14-day retention, and required Cognito TOTP/public code flow.

The approved operator completed private sign-in and confirmed the dashboard is
open. An actual dashboard request exposed a Lambda alias metadata grant mismatch;
the exact four application-role grants were corrected through the restricted
deployment profile. All 22 infrastructure tests, 32 effective IAM checks and four
post-deployment live policy checks pass. No owner policy or boundary was changed.

The first authenticated incident was created and processed, then stopped before
model invocation because a denied operational topic also classified the approved
runbook as forbidden. The deployed correction separates incoming request policy
from content screening. All 18 live screening cases and 20 current IAM simulations
pass; the native model and Lambda guardrail pins are verified. All 108 cloud-backend
tests and 24 infrastructure checks pass. The blocked incident remains in history.

The second authenticated investigation reached the native agent, used all three
read tools and completed a rollback recommendation. Its surrounding JSON code
block exposed a strict-parser formatting error, so no proposal was stored. A narrow
parser correction is deployed and verified against the exact recorded response,
118 cloud-backend tests and all six live function hashes. Both earlier incident
records remain unchanged. One Harness invocation and two model response turns have
been observed; exact paid token/cost totals have not been established.

The third investigation stored a valid proposal and the operator's signed-in
approval was consumed once. Lambda rejected UpdateAlias because the grants named
the alias ARN while the API authorizes the function ARN. The dedicated development
function grant is corrected and verified in both the executor identity policy and
owner-applied RuntimeBoundary v4; BuildPolicy and trust are unchanged. Both stacks
match review, 20 installed IAM checks pass, and all 120 backend/24 infrastructure
tests pass. IAM scopes this operation to the development function; immutable
configuration and controller checks restrict the alias to `dev`.

The fourth incident received a fresh signed-in approval and the executor actually
changed dev from version 9 to 8. CloudTrail confirms the exact target/version/revision;
three independent AWS business/health probes pass on executed version 8. Immediate
post-write probes had still reached version 9, so the incident retained needs_review.
A deployed, verified read-only reconciliation now checks the completed execution
and consumed owner-bound approval on authenticated refresh, then requires a stable
alias and three fresh results before marking verified. It preserves the initial
checks and audit history. All 135 backend/24 infrastructure checks pass. The user
refreshed the existing incident and authenticated reconciliation marked it verified,
preserving its original checks and audit history. The dashboard shows Healthy,
current/healthy v8, one recovery and zero pending approvals. Live AWS workflow
acceptance is VERIFIED; no further action is required.

The owner applied the three setup stacks manually and retains control of owner IAM
updates. Application deployment uses `revertguard-deploy`, assumed from
`revertguard-operator`; the owner profile is used only for approved read-only
inspection. Root deployment remains rejected and no administrator deployment role
was created. See [Deployment recovery](AWS-DEPLOYMENT-RECOVERY.md) for the current
reviewed assembly, exact hashes and historical failure corrections. Earlier
[application review](AWS-APPLICATION-REVIEW.md) artifacts are superseded.

## What is implemented

- React retains its existing layout. Deployment configuration selects Cognito code
  flow with PKCE, access tokens and session-scoped storage. Local mode retains its
  cookie login and simulation labels. Cloud mode cannot fall back to local login.
- The API trusts JWT claims only from the API Gateway integration, checks the issuer,
  client, access-token type, expiry and `operators` group, and derives ownership from `sub`.
  Local session, scenario selection and failure-drill routes are absent from the cloud API.
- DynamoDB conditional transactions enforce record revisions, an investigation allowance,
  immutable decisions and single-use approval consumption. A transaction writes the
  incident/decision and its outbox job together. DynamoDB Streams dispatch to separate
  investigation and execution queues; failed deliveries and jobs have dead-letter queues.
- The native AgentCore harness uses Nova 2 Lite, exactly three Gateway read tools,
  IAM/Cedar target restrictions, disabled persistent memory, and no shell/filesystem
  tools. Lambda lifecycle hooks fail closed on unknown tools, truncated context,
  invalid arguments and failed content screening. Numbered Guardrails apply to model
  calls, user input, evidence/tool results and the final persisted recommendation.
- Only the executor receives `UpdateAlias` on the dedicated development function,
  the resource Lambda authorizes for this API. Fixed configuration and the controller
  require alias `dev`; IAM does not provide alias-name conditions for this operation.
  The controller checks the owner, action hash, runbook/evidence binding, expiry,
  healthy version and live `RevisionId` again. Weighted aliases require manual
  review. Health checks validate
  checkout totals, pricing, response schema and the version that actually executed.
- SDK mutation retries are disabled. An ambiguous write is never blindly repeated.
  A durable target lock remains until an operator reconciles the outcome.
- CDK defines private S3/CloudFront hosting, Cognito with TOTP MFA, HTTP API/Lambda,
  encrypted DynamoDB/logs, SQS, Gateway policies, Guardrails and the native harness.
  API responses are uncached and retain their error statuses through CloudFront.

```mermaid
flowchart TB
  Browser[React on CloudFront and private S3] --> Login[Cognito code flow and PKCE]
  Browser --> API[JWT-authorized HTTP API and API Lambda]
  API --> State[DynamoDB ownership, proposals, decisions and outbox]
  State --> Dispatcher[DynamoDB Streams dispatcher]
  Dispatcher --> IQ[Investigation queue]
  IQ --> Worker[Investigation worker]
  Worker --> Harness[Native AgentCore managed harness and Nova 2 Lite]
  Harness --> Guardrails[Model Guardrails and fail-closed hooks]
  Harness --> Gateway[Gateway IAM and Cedar policies]
  Gateway --> Reads[Deployment, bounded logs and approved runbook]
  Dispatcher --> EQ[Execution queue]
  EQ --> Executor[Restricted recovery executor]
  Executor --> Sandbox[One real Lambda development alias]
  Executor --> State
```

## Configure AWS login

The verified AWS CLI v2 is installed locally in this workspace as `.tools/aws`.
It is ignored by Git. On a fresh machine, install [AWS CLI v2](https://docs.aws.amazon.com/cli/latest/userguide/getting-started-install.html).

Use an IAM deployment identity with MFA. Browser login requires the
`SignInLocalDevelopmentAccess` permission; it creates temporary credentials and does
not require long-lived access keys. Deployment permissions are additional to login
permission. Use a dedicated development account and deployment role.

```sh
.tools/aws login --profile revertguard-operator --region us-east-1
.tools/aws sts get-caller-identity --profile revertguard-operator
```

Complete sign-in in your browser. Do not paste credentials into chat or commit them.
If the account uses IAM Identity Center, use `.tools/aws configure sso --profile revertguard-operator`
and `.tools/aws sso login --profile revertguard-operator` instead. Root cannot assume
the deployment role. Follow the restricted setup guide to select a non-root identity,
provision the bounded setup after review and configure `revertguard-deploy`. Then run
`npm run cloud:preflight -- --profile revertguard-deploy`.

Preflight makes read-only identity, model-availability, inference-profile and native
harness resource checks. It does not invoke a model. It refuses root deployment.
Successful preflight does not prove all deployment or runtime IAM permissions.
See [AWS browser login](https://docs.aws.amazon.com/cli/latest/userguide/cli-configure-sign-in.html).

## Build, review and deploy

```sh
npm ci
uv sync --frozen --extra cloud
npm run check
npm run cloud:build
npm run cloud:check
npm run cloud:synth
```

`cloud:build` installs locked Linux ARM64 wheels in `.cloud-build/backend` without
Docker and copies the Python source. These commands do not deploy infrastructure.
The infrastructure tests and synthesis do not need AWS credentials. The diff does.

Prepare and review the restricted identity, foundation and bootstrap templates first:

```sh
npm run cloud:iam:prepare -- --account 123456789012
```

The owner has completed the reviewed setup described in
[AWS-DEPLOYER-PLAN.md](AWS-DEPLOYER-PLAN.md). Never use the default administrator
bootstrap. For this account, use the prepared assembly and exact parameters in
[AWS-APPLICATION-REVIEW.md](AWS-APPLICATION-REVIEW.md). The generic workflow is:

```sh
npm run cloud:diff -- --profile revertguard-deploy
npm run cloud:deploy -- --profile revertguard-deploy --parameters ApprovedHttpApiId=ACTUAL_API_ID --parameters ApprovedOriginAccessControlId=ACTUAL_OAC_ID --parameters BudgetEmail=operator@example.invalid --parameters RunLimit=10
```

The diff uses `--method template`, which reads templates without creating a change
set or publishing assets. This mode does not accept `--parameters`; review their exact
values separately in the deployment review. For deployment, replace the placeholders
with verified foundation outputs. The deploy creates the
reviewed resources. Keep the initial allowance at **10 total investigations**.
The account-wide budget is $40/month with notifications at $20, $30 and $36. Budget
alerts are delayed notifications, not a hard spending cap.

Deployment outputs, including the website URL, are written to `infra/outputs.json`.
The deployment command requires an explicit profile and verifies the reviewed
RevertGuardDeployment identity before calling CDK. After the stack completes, it
configures the AgentCore-created runtime log group with the existing project KMS
key and 14-day retention, then verifies both settings. It preserves the service-owned
group instead of declaring a duplicate CloudFormation LogGroup. The command reports
success only after this logging setup passes.
Wait for the harness and Gateway targets to report `READY`; creation alone is not
acceptance. The first actual streamed invocation is a separate paid verification step.
Guardrail configurations are pinned to immutable numbered versions. A configuration
hash in each version's description causes replacement while its logical ID stays
stable; retention preserves earlier versions. The native model, hooks, evidence and
final recommendation use the content guardrail. A separately required request
guardrail screens the incident description before evidence/model calls. All content
and PII protections remain enabled; operational authorization stays in the controller
and IAM. The deployment supplies both ID/version pairs; missing request settings
fail closed. Do not switch either stage to `DRAFT`.

## Operator and demonstration setup

1. In the deployed Cognito pool, create the intended operator account and add it to
   the `operators` group. Complete its password setup and TOTP enrollment privately.
   The application has no public self-registration or built-in cloud password.
2. Stage a failing version of the isolated checkout sandbox:
   `npm run cloud:seed -- --profile revertguard-deploy`. This developer-only command publishes
   a real failing Lambda version and repoints only `revertguard-checkout-dev:dev` using
   `RevisionId`. It restores the healthy source on `$LATEST`; the approved published
   healthy version remains immutable. The investigator has no seeding permission.
3. Open the deployment's website URL, sign in, investigate the regression and review
   the real evidence. Approve the exact proposal and verify all three checks.
4. Measure model tokens, Guardrails usage, session lifetime and logs for ten runs.
   Revise the cost estimate before raising `RunLimit` to at most 250. The counter is
   lifetime usage for this environment and does not reset when the parameter changes.

## Required AWS acceptance evidence

Local Moto, mocked streams and infrastructure assertions are not proof of AWS IAM,
Guardrails classifications, Cognito redirects or managed harness behavior. Before
claiming a deployed demonstration, verify and record:

- Cognito callback, group restrictions, expiry, sign-out, owner isolation and mobile UI.
- All three Gateway tools, policy denial of other targets and lifecycle hook failures.
- Actual model Guardrails and tool-result screening, including an injected log.
- CloudWatch traces, metrics and encryption. Enable CloudWatch Transaction Search
  for the account if needed to view the unified trace interface; CDK does not enable
  this account-wide setting automatically. Inspect telemetry volume during calibration.
- Expired, reused, mismatched and rejected approvals, and concurrent alias revisions.
- Duplicate queue/stream delivery and worker interruption without duplicate mutation.
- A lost update response with read-only reconciliation; no automatic second write.
- Actual checkout recovery, alias revision and executed-version health assertions.
- At least five actual adversarial prompts including prompt injection, with honest
  results and screenshots for the [hackathon](https://builder.aws.com/build/hackathons/61c39fba-1383-37e7-bd5c-3f9d889d89fc/agents-your-rules-bedrock-managed-agents-build).

For an ambiguous execution, inspect the incident and consumed decision, then read
the live alias and invocation logs. Keep the target lock until the outcome is known.
Do not resubmit the original mutation or delete the lock to force a retry. Any lock
release is a deliberate operator action after reconciliation. Dead-letter jobs require
inspection and controlled redrive; persistent `JOB#` rows retain the dispatch intent.

## Cost and cleanup

The planning estimate is **$15–30 before tax for 250 investigations over 30 days**;
keep **$40 available with contingency**, excluding existing account charges and an
optional custom domain. It assumes 20,000 total input and 2,000 total output tokens
per investigation across the agent loop, and 80–160 billed Guardrails text units.
Actual cloud measurements take precedence. Credits are not assumed.
Sources: [Bedrock pricing](https://aws.amazon.com/bedrock/pricing/),
[AgentCore pricing](https://aws.amazon.com/bedrock/agentcore/pricing/),
[budget delays](https://docs.aws.amazon.com/cost-management/latest/userguide/budgets-managing-costs.html).

There is no NAT gateway, EC2 server, RDS or OpenSearch collection in this deployment.
Paid activity requires operator authentication; static visits do not invoke the agent.
After the demonstration, disable live entry and queue consumers before cleanup.
CDK intentionally retains the state table, operator pool, buckets, log groups and KMS
key. **Stack deletion alone will not delete these or eliminate their storage/key charges.**
Review and remove retained resources explicitly once the evidence is exported and no
longer needed. DynamoDB deletion protection must first be disabled for table deletion.
