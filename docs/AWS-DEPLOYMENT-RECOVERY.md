# Application deployment recovery — 23 November 2026

> Public source note: historical account identifiers, operator identity and personal paths below use placeholders. Original private verification records remain in ignored build artifacts.

## Current state

Application deployment succeeded: RevertGuardDev is UPDATE_COMPLETE. The deployed
assembly is `reconciliation-cdk.out`, SHA-256
`69439b55180f1afa1fb9c49c0bfe38cf7f3d79f22c450ce7995b8c7bcc9094ed`.
The deployment command completed its actual runtime log setup and verified the
existing project KMS key and 14-day retention. All 12 retained baseline definitions
remain unchanged. The original full deployment added 68 resources; the latest
screening follow-up added a content guardrail and numbered version. The latest
diff changes only six code assets for authenticated read-only reconciliation. There
are no additions or removals in this diff and there are 82 logical resources.

Website: https://d2djp5uky1a2hf.cloudfront.net

Actual readiness checks pass: Harness and underlying runtime READY, Gateway and
its one Lambda target READY, policy engine and three Cedar policies ACTIVE, exactly
three allowed read tools, all ten app roles on the runtime boundary, admin-only
Cognito with required TOTP/public code flow, cloud-mode website config matching the
actual pool/client, health endpoint 200/cloud/no-store, and unauthenticated session
401. The actual public Cognito sign-in form also responds 200.

Cognito accepted the setup email for the approved application operator and its
operators-group membership is verified. The operator confirmed that the signed-in
dashboard is open after completing the private password and authenticator steps.
No password, MFA code, QR seed, cookie or access token was read or logged by the
agent. Actual DynamoDB records now verify authenticated incident creation for the
expected owner and execution of its investigation worker. The first incident,
`e3a76652ae8142d8bf6aaee3f5786138`, stopped during runbook screening before a model
recommendation, proposal or execution. Its blocked audit record is preserved.
A second incident, `3e08a6296a6841cb87766888a44422a9`, reached the native managed
agent, successfully used all three read tools and completed a recommendation for
version 8. The worker rejected its JSON code-block formatting before creating any
proposal. Its failed audit record is also preserved. A third incident,
`432276ba55e147c7b6ec69050956a777`, created a valid stored proposal. The signed-in
operator approved its exact action and the executor consumed the decision once.
Lambda then denied UpdateAlias on the unqualified function ARN; the alias stayed
on version 9. The consumed decision and blocked audit record are preserved.
The fourth incident, `3619b42a7bed4e878ed9cac87924dcb8`, received a fresh signed-in
approval and successfully changed the development alias from version 9 to 8.
CloudTrail confirms the exact executor, dev alias, version and approved revision.

The development alias now points to immutable approved version 8 with revision
`e64ad11c-d6e1-4d7e-822a-3cd6476c19e3`. Independent AWS invocations pass checkout,
pricing and contract checks on executed version 8. The immediate post-write probes
had still executed version 9, leaving the incident in needs_review despite the
successful alias update. The reconciliation correction is deployed and verified.
The operator's signed-in refresh reconciled the existing incident to verified at
16:44:07 UTC. All three checks pass and the initial failed results/audit remain
preserved. The dashboard confirms Healthy, current/healthy v8, one recovery and zero
pending approvals. Physical recovery and authenticated workflow acceptance are
VERIFIED. Four lifetime investigations were created; the cap remains ten.
No further action is required.

Current evidence: `cloud-readiness-verification.json`,
`application-operator-setup.json`, `public-login-readiness.json`,
`healthy-sandbox-baseline.json`, `signed-in-recovery-stage-preflight.json`,
`live-recovery-fixture-stage.json`, `live-recovery-observation.json`,
`.cloud-build/runtime-logging-setup.json`, and `native-logs-full-deployment.log`.
The current permission correction is recorded in `alias-read-review.json`,
`alias-read-live-verification.json` and `alias-read-deployment.log`.
Current screening evidence: `guardrail-screening-diagnosis.json`,
`screening-split-review.json`, `screening-split-live-evaluation.json`,
`screening-split-live-verification.json`, `fresh-recovery-evidence.json`, and
`screening-split-deployment.log`.
Current parser evidence: `managed-investigation-trace-summary.json`,
`fenced-response-replay.json`, `fenced-response-review.json`,
`fenced-response-live-verification.json` and `fenced-response-deployment.log`.
Current alias-update evidence: `approved-execution-denial-diagnosis.json`,
`first-managed-proposal-verification.json`, `alias-update-owner-review.json`,
`alias-update-review.json`, `alias-update-live-verification.json` and
`alias-update-deployment.log`.
Current recovery and reconciliation evidence: `approved-rollback-cloudtrail.json`,
`post-rollback-independent-verification.json`, `reconciliation-review.json`,
`reconciliation-live-verification.json` and `reconciliation-deployment.log`.
Final acceptance: `cloud-recovery-acceptance.json` and
`live-recovery-observation.json` verify the terminal result, immutable decision,
single successful CloudTrail alias update, current revision and health.
Owner policies remain BuildPolicy v10 /
RuntimeBoundary v4, with the v11 service role present; owner IAM writes by the agent
remain zero.

## Successful rollback and propagation reconciliation

The fourth incident stored a proposal at 16:00:29 UTC and the operator approved it
at 16:00:33 UTC, before its five-minute expiry. The decision was consumed once.
CloudTrail records one successful executor UpdateAlias call at 16:00:37 UTC with
Name dev, FunctionVersion 8 and the approved original RevisionId. Its response
records the new stable revision above. The immediate three Lambda invocations
still executed version 9; the controller correctly withheld a verified result.
Later independent checkout, pricing and contract probes all pass on version 8.

Authenticated incident reads now reconcile only needs_review records containing a
completed execution and an exactly bound, consumed owner approval. Reconciliation
checks the full proposal scope/hash, immutable decision, desired alias version,
stable revision and three fresh business/health results. It sends no alias update
or model invocation. Expiry still prevents dispatch; it does not prevent observing
an already completed write. Unknown writes without a completed execution record
remain subject to manual review. Conditional persistence preserves the original
execution as initial_execution and adds a new audit event rather than replaying
the consumed approval or rewriting history.

All 135 cloud-backend tests and 24 infrastructure checks pass, including changed
scope/hash/owner/decision controls, stale versions, business failures, revision
changes, outages, private ownership and idempotent reconciliation. ARM64 packaging,
strict synthesis and lint/format checks pass. Deployment changes six code assets
only; IAM, model limits, guardrails, environment and the approval/alias-dispatch
implementation are unchanged. The live template, deployed controller source and
all six installed code hashes match review. Public cloud health returns 200 and
runtime logs retain project encryption and 14-day retention.

The signed-in dashboard subsequently refreshed the existing incident. Read-only
reconciliation saved verified with three passing version-8 results and audit event
7, while preserving the original zero-pass execution. The original decision remains
consumed once, the alias revision is unchanged, the target lock is absent and the
investigation counter remains four. The user's screenshot independently shows
Healthy, v8, Recoveries 1 and Awaiting approval 0. Final target acceptance is VERIFIED.

## Alias update authorization correction — deployed and verified

The third investigation completed and stored a proposal for dev version 9 to 8,
binding the operator, exact function, region, revision, runbook, three evidence IDs
and five-minute expiry. The action hash was independently verified. The operator's
signed-in approval was recorded and consumed once before expiry. The executor's
GetAlias calls succeeded, but CloudTrail's `UpdateAlias20150331` event records an
AccessDenied on the unqualified `revertguard-checkout-dev` function ARN. No alias
write occurred and the target lock was released after the definite rejection.

Lambda authorizes UpdateAlias against the function resource, rather than the
alias ARN originally granted. The corrected identity grant and runtime boundary
name only the dedicated development function ARN. IAM provides no alias-name
condition for this operation; immutable `dev` configuration and the authenticated
controller enforce the alias restriction. Other functions, regions and accounts
remain denied. No production resource grant was added.

The owner manually applied `RevertGuardIdentity-alias-update-v12.template.json`,
SHA-256 `505d8eb1ad8fbb0d9f1e882343c26078c1a2fd11a6bf3cfa1e7f35972ca6d973`.
It modifies only RuntimeBoundary, without replacement. BuildPolicy, deployment
trust and the service-linked role are unchanged. Restricted application deployment
modifies one executor IAM policy and no code, environment, model, guardrail or
other resource. Both stacks are UPDATE_COMPLETE and match their reviewed templates.
Installed policies are BuildPolicy v10 and RuntimeBoundary v4; all 20 effective
IAM checks pass. Access Analyzer reports no findings for the changed boundary.

All 120 cloud-backend tests, 24 infrastructure checks, strict synthesis and
lint/format checks pass. Two added tests verify that both decision and execution
reject a production alias even with internally consistent action hashes. Approval
and execution implementation remains byte-for-byte unchanged. Fresh fixture
evidence passes content screening. No failed job or consumed approval is replayed;
a new signed-in investigation and proposal are required to verify actual recovery.

## Completed recommendation formatting correction — deployed and verified

The second authenticated incident produced one native Harness invocation and two
observed Bedrock response turns. The final response ended normally with `end_turn`
and contained the expected strict recommendation fields: rollback to version 8,
with deployment, errors and runbook evidence. One surrounding JSON Markdown fence
caused the original parser to reject it. No proposal or recovery write occurred.

The parser now accepts raw strict JSON or one complete JSON/unlabelled code block
covering the entire response. It still rejects surrounding prose, multiple or
incomplete blocks, unknown fields, incorrect field types and incomplete streams.
The exact recorded response passes offline replay; it is not replayed as a job and
the failed incident is not converted into a proposal.

All 118 cloud-backend tests, Ruff lint/format, ARM64 packaging and strict synthesis
pass. The reviewed deployment changes only six Lambda code asset references. IAM,
guardrails, model limits, environments and approval/execution checks are unchanged.
Live CloudFormation matches the reviewed template; all six installed function
hashes match the reviewed ZIP, whose parser matches source. The public cloud health
endpoint returns 200. No new model invocation was used to verify this correction.
Exact paid token/cost totals have not been established from the trace summary.

## Request policy and content screening — deployed and verified

Standalone reproduction showed that the first guardrail's composite operational
topic blocked the approved runbook itself. Splitting its wording into four topics
did not solve the classification problem: the version-2 evaluation passed 10 of 14
cases, blocking valid runbook and recommendation content. That failed evaluation
is preserved as `guardrail-topics-live-evaluation.json`; it is not acceptance.

Operational request topics now screen only the incident description, before
evidence collection or model invocation. They remain pinned to the unchanged
request guardrail `z7mngdrehiw8`, version 2. Evidence, complete invocation context,
tool results and recommendations use content guardrail `o8z31ea2i5nr`, version 1.
Both retain all six existing content-filter strengths, prompt-attack screening and
all three sensitive-information BLOCK rules. The content guardrail retains the
privilege-escalation and credential-disclosure topics. No content bypass or trusted
runbook exemption was added. Missing request configuration and screening failures
stop the worker before it can invoke the model.

The controller continues to authorize exact targets, versions, revisions, owners,
expiry and single-use approvals. Approval/execute implementation is byte-for-byte
unchanged (SHA-256 `3e1f378a7b3ee8292f6668f9d0ae167e811adc63227aaf0af1e3482264c09838`).
Topic classification of runbook language is not used as action authorization.

All 108 cloud-backend tests, 24 infrastructure tests, ARM64 packaging, strict
synthesis, lint and formatting checks pass. The reviewed diff adds exactly the
content guardrail/version, modifies ten application resources, and removes none.
Live deployment is UPDATE_COMPLETE; its exact template, native model guardrail
pin/IAM condition, four Lambda environment pins and 20 current IAM simulations
are verified. All 18 fixed live screening cases pass, including legitimate runbook
and recommendation content plus prohibited incoming operational requests, prompt
injection, privilege escalation and credential disclosure. Fresh sandbox error
evidence and its complete invocation context also pass the content guardrail.
These checks invoke no managed agent model and create no approval or alias change.

## Alias metadata authorization correction — deployed and verified

The signed-in dashboard exposed an actual `AccessDeniedException`: Lambda
`GetAlias(FunctionName=..., Name=dev)` authorizes the sandbox function ARN, while
the API, investigator, read-tool and executor identity policies granted that read
on the qualified alias ARN. The runtime boundary already permitted the function
read. The correction changes `GetAlias` to the exact sandbox function ARN in all
four roles. Invocation remains limited to the development alias and approved
healthy version; only the executor can update the development alias.

All 22 infrastructure tests, strict offline synthesis and formatting checks pass.
The exact live-template comparison contains four IAM-policy modifications and no
resource additions/removals or other property changes. All 32 effective IAM checks
pass, including negative controls for unrelated targets, unqualified/failing-version
invocation and function deletion. Restricted deployment completed successfully;
the live template matches the review and all four installed grants now evaluate to
allowed. The alias remains on fixture version 9 with its original staged revision.
No owner policy, boundary or deployment trust changed. The native logging setup
remained encrypted with 14-day retention and required no metadata writes.

The fixture and permissions are actual cloud checks. Authenticated incident
creation, a managed-model recommendation, the operator's exact approval and an
executed recovery remain pending.

## Native log-group collision correction — deployed and verified

The owner applied v11 successfully. Exact live verification confirms the standard
Runtime Identity service role and its AWS-managed policy; BuildPolicy stays v10,
RuntimeBoundary stays v3, and deployment trust/attachments/sessions are unchanged.
The native Harness and its runtime then created successfully. The next deployment
failure was a duplicate declaration: AgentCore had already created its runtime log
group before CloudFormation attempted to create the same named group.

The corrected 80-resource application assembly is `native-logs-cdk.out`, SHA-256
`d091b78e748021b2bbbe415aafa81c7bc2c93dfe084d285ff00f807f4971b83e`.
It removes the never-owned HarnessTraceLogs declaration and changes only two
WebConfig dependency lists. The 12 baseline definitions are unchanged; the full
baseline diff is 68 additions, no modifications and no removals. Service-created log
data is preserved.

`npm run cloud:deploy` now verifies the reviewed deployment identity before invoking
CDK, then configures and verifies the native runtime log group's existing project
KMS key and 14-day retention before the deployment command can succeed. It rejects
owner/wrong-account identities, unrelated group names and unexpected existing keys.
It does not create/delete log groups or change IAM. Submissions are recorded before
writes, SDK retries are disabled, and a subsequent run reads/skips applied settings.
The full readiness check also requires native logging encryption and retention.

All 21 infrastructure checks, 8 deployment-control tests, strict synthesis and
format/lint checks pass. Actual restricted-profile calls successfully configured
and verified the already-created runtime log group using the existing project key
and 14-day retention. This verifies the metadata operations, not model acceptance.
No model has been invoked; app invitation, login and real recovery remain pending.

Evidence: `native-logs-review.json`, `native-existing-log-configuration.json`,
`native-logs-rollback-verification.json`, `native-logs-live-diff.txt` and
`runtime-identity-slr-full-deployment.log`. The standard service role and the actual
native Harness creation are now proven; no owner policy change is required for the
logging correction.

## Runtime Identity service role — manually applied and verified

The application execution-role trust correction passed the previous role-validation
gate. Native runtime creation now fails because the account lacks
`AWSServiceRoleForBedrockAgentCoreRuntimeIdentity` and the restricted application
builder cannot create service-linked roles. Owner read-only GetRole confirms it is
absent. All five AgentCore service-linked-role categories were reviewed against the
concrete application configuration: only Runtime Identity is required here; VPC,
private Gateway/identity networking and Instances compute are not configured.

The owner manually applied this exact file. Live verification confirms the standard
AWS-managed service role, its service principal and its attached AWS managed policy:

`/path/to/revertguard/.cloud-build/application-recovery/RevertGuardIdentity-runtime-identity-v11.template.json`

SHA-256: `d31b61e6d7db26be553e557d913779e972ebc9be105b4c2e40fae3b2987eb822`.
Update the existing RevertGuardIdentity stack in us-east-1, keeping
DeploymentPrincipalArn unchanged. Preview: **Add AgentCoreRuntimeIdentity only**,
type **AWS::IAM::ServiceLinkedRole**, with no Modify or Remove rows. The service name
is `runtime-identity.bedrock-agentcore.amazonaws.com`; no custom suffix or custom
permissions are supplied. Retain policies preserve this account prerequisite.

Every existing owner template resource is byte-for-byte structurally unchanged.
BuildPolicy v10, RuntimeBoundary v3, deployment trust, attachments and session limits
stay unchanged. The builder gains no service-linked-role create/edit/delete rights.
All 36 local IAM tests and AWS template validation pass. No owner IAM write was made
by the agent. The owner performed the update manually. Exact live checks confirm BuildPolicy v10,
RuntimeBoundary v3, unchanged deployment trust/attachments/sessions and a matching
four-resource owner template. The same reviewed application deployment has resumed.

The application assembly stays `harness-role-cdk.out` (c82d98e4...9944). Its earlier
20 infrastructure checks, strict synthesis, zero trust-policy validation findings,
and reviewed 69-addition/zero-change baseline diff remain applicable. Application
rollback completed with zero deletion failures. The exact 12-resource baseline is
preserved, and direct restricted reads confirm the failed Harness, Gateway and
worker mapping are absent. Actual readiness, invitation, login and real recovery
remain pending; no model has been invoked. Nova availability and profile metadata are
AUTHORIZED/AVAILABLE/ACTIVE, and restricted Cognito reads verify required TOTP and
admin-only creation in the still-empty pool.

Evidence: `runtime-identity-slr-review.json`, `application-login-preflight.json`,
`native-model-readiness-metadata.json` and `harness-role-full-deployment.log`.
AWS documents the account prerequisite in
[AgentCore service-linked roles](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/service-linked-roles.html)
and the owner-managed declaration in
[CloudFormation ServiceLinkedRole](https://docs.aws.amazon.com/AWSCloudFormation/latest/TemplateReference/aws-resource-iam-servicelinkedrole.html).

## Application execution-role correction — trust gate passed

The owner-applied v10 identity update is exactly verified live: BuildPolicy v10 /
RuntimeBoundary v3, with unchanged deployment trust and one-hour sessions. Actual
restricted missing-mapping lookup now returns ResourceNotFound, and the next cloud
deployment passed the runtime endpoint permission gate. Harness creation instead
failed execution-role validation. The role exists and trusts only a harness ARN;
AgentCore Runtime additionally needs the generated runtime ARN as a trust source.
CloudTrail confirms the managed runtime name is `harness_RevertGuard_Investigator`.

The corrected application assembly is `harness-role-cdk.out`, SHA-256
`c82d98e4e622e2c359dc63a6f1bad5226ace88260faf30aec76b41684a9b9944`.
Only `HarnessRoleB55BF37F` differs from the prior reviewed assembly. It now trusts
the exact RevertGuard_Investigator harness prefix and the corresponding managed
runtime prefix, in account 123456789012 / us-east-1, with the existing SourceAccount
condition and service principal. Role permissions, runtime boundary, all other
application resources and owner setup policies are unchanged. This application-role
correction uses the already-authorized restricted deployment profile.

All 20 infrastructure checks, strict offline synthesis, formatting, and AWS trust
policy validation pass; Access Analyzer reports zero findings when validated as
AWS::IAM::AssumeRolePolicyDocument. The baseline diff remains 69 additions, with no
modifications or removals to the 12 preserved resources. Rollback completed cleanly with zero deletion failures. Direct checks confirm
the failed Harness, Gateway and mapping are absent and the exact 12-resource baseline
is restored. Deployment has resumed from the reviewed corrected assembly. Actual Harness readiness, login
and real recovery remain unverified. No model has been invoked.

Evidence: `harness-role-review.json`, `harness-role-trust-policy.json`,
`harness-role-trust-validation.json`, `harness-role-failed-runtime-event.json` and
`runtime-endpoint-full-deployment.log` under the recovery folder. AWS documents
[Runtime service trust](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/runtime-permissions.html)
and the [trust-policy validation type](https://docs.aws.amazon.com/access-analyzer/latest/APIReference/API_ValidatePolicy.html).

## Runtime endpoint correction — manually applied and verified

The manually applied event-mapping-v9 update is exactly verified live: BuildPolicy
v9 and RuntimeBoundary v3. The next deployment successfully created Gateway, its
Lambda target, the DynamoDB worker mapping and all three Cedar policies. Harness
creation then failed the dependent `CreateAgentRuntimeEndpoint` authorization on
`runtime/*`. CloudTrail confirms the failed CreateAgentRuntime request carried
`project=revertguard`. The application has returned to UPDATE_ROLLBACK_COMPLETE.

Direct AWS reads verify all 12 preserved resources remain present, including the
enabled key, protected encrypted table, private buckets, empty MFA-required Cognito
pool and seven encrypted log groups. The failed Harness, Gateway and mapping are
verified absent; no orphan cleanup write is necessary. Mapping rollback polling
reported AccessDenied after the mapping disappeared because missing resources have
no FunctionArn context. Read-only regional discovery addresses that polling case.

The owner has manually applied the correction; exact live checks confirm
BuildPolicy v10 / RuntimeBoundary v3 and unchanged trust/attachments/session duration:

`/path/to/revertguard/.cloud-build/application-recovery/RevertGuardIdentity-runtime-endpoint-v10.template.json`

SHA-256: `10599345bead34fa3b98c809e5b983e379df644b620a6e966233057e9c669755`.
Only BuildPolicy changes, with Replacement False. Runtime creation gains its default
endpoint dependency under the existing required project request tag and us-east-1
condition. GetEventSourceMapping gains read-only regional metadata access, including
missing mappings; create/update/delete remain constrained to project functions.
Role tagging is compacted to the equivalent two-action selector `iam:*tagRole`.
RuntimeBoundary, trust, attachments and session duration are unchanged.

The build document is 6,078 characters, or 6,134 with maximum-length supported
bindings, below the 6,144-character quota. All 35 local IAM tests and 38 combined
identity/boundary simulations pass. All 233/233 document permission simulations pass. Syntax and template
validation report zero errors. These are document
checks, not proof of native Harness creation or application readiness.

The application assembly remains `event-mapping-cdk.out`, SHA-256
`a522524fc9a0ed6f1f72b2c9cc709ad8736a7588de77209fbdde59a2da161ae7`.
The restricted role now observes ResourceNotFound for the deleted mapping, and the
actual CloudFormation principal passes the tagged endpoint-creation simulation.
No owner IAM update or model invocation was performed by the agent. Application
login, user invitation and real recovery remain pending. Current evidence is in
`runtime-endpoint-review.json`, `runtime-endpoint-owner-review.json`,
`runtime-endpoint-preflight.json`, `runtime-endpoint-preserved-baseline.json` and
`runtime-endpoint-combined-simulations.json` under the recovery folder.

AWS documents the runtime endpoint dependency in the
[AgentCore authorization reference](https://docs.aws.amazon.com/service-authorization/latest/reference/list_bedrock-agentcore.html).

## Event-mapping correction — applied; subsequent deployment rolled back

The owner applied event-mapping-v9. Exact live checks confirm **BuildPolicy v9 /
RuntimeBoundary v3**, unchanged deployment trust/attachments/session duration, allowed
mapping tag permissions and paired workload-identity parent/child authorization.
The failed Gateway and its temporary recovery role have been deleted. Deployment
has resumed using `.cloud-build/application-recovery/event-mapping-cdk.out`, with
69 additions and no modifications/removals to the 12 preserved baseline resources.
Actual application readiness, login and cloud recovery remain unverified. No model
has been invoked.

The preceding attempt created Gateway and its Lambda tool target successfully, then
failed on `lambda:TagResource` for the DynamoDB worker's event-source mapping. Lambda
tag calls do not provide the FunctionArn context supported by mapping lifecycle
operations. Rollback also failed to delete the Gateway identity because that API
requires authorization on both its child ARN and the shared parent directory. Its
service role had already been deleted, leaving a failed, target-free Gateway.

The v9 file was manually applied from:

`/path/to/revertguard/.cloud-build/application-recovery/RevertGuardIdentity-event-mapping-v9.template.json`

SHA-256: `f591fbb23d6d6b48fbc630331bcd42283051dd8f604f89593ad3b9833b253f35`.
Only **BuildPolicy** changes. Mapping create/get/update/delete operations remain gated
by AWS's trusted project FunctionArn context. Mapping tagging now requires the project
request tag for new resources or existing project ownership for tag management, within
this account and region. Existing resources cannot be relabelled to another project.
Workload identity create/get/update/delete APIs now have their required parent grant;
the separate child grant still restricts access to project Gateway/Harness identities.
This does not grant directory-management or token-vending APIs.

The build document is **6,061 characters**, or **6,117** with maximum-length bindings.
**32 IAM tests, 19 infrastructure checks**, strict synthesis, AWS syntax/template
validation, **214/214 document simulations** and **16/16 paired parent/child simulations**
pass. The three mapping definitions previously excluded tags; they now explicitly carry
the project/environment tags used by the authorization checks. These are the only
three changed application resources relative to the preceding assembly. All 81 logical
IDs and the 12 baseline definitions are preserved. New application template SHA-256:
`a522524fc9a0ed6f1f72b2c9cc709ad8736a7588de77209fbdde59a2da161ae7`.

Cleanup used only the restricted deployment profile. The failed Gateway was verified
as stack-owned, FAILED and target-free. Because AWS required its deleted service-role
reference, the exact former app-role ARN was briefly restored with a one-hour limit,
the existing runtime boundary, exact Gateway/account trust, and zero identity policies.
The Gateway was then deleted and verified absent; the empty role was removed. No
owner setup IAM was changed by the agent and no preserved data resource was removed.

Current evidence: `event-mapping-review.json`, `event-mapping-live-verification.json`,
`event-mapping-permission-validation.json`, `event-mapping-identity-parent-simulations.json`,
`failed-gateway-temporary-role.json`, and `event-mapping-full-deployment.log`.
Authorization details are documented in the
[Lambda reference](https://docs.aws.amazon.com/service-authorization/latest/reference/list_lambda.html)
and [AgentCore reference](https://docs.aws.amazon.com/service-authorization/latest/reference/list_bedrock-agentcore.html).

## Earlier Gateway identity correction — applied and verified

The owner has applied gateway-identity-v8. Exact live checks confirm **BuildPolicy v8 /
RuntimeBoundary v3**, unchanged trust/attachments/session duration, an allowed Gateway
identity creation simulation for the actual CloudFormation role, and successful
restricted log discovery and application-scoped template-summary reads. The concrete
diff is identical to the previous reviewed 69 additions, with no resource removals or
modifications. Deployment has resumed from the 12-resource baseline through the
restricted role. Application readiness and real recovery remain unverified.

The log-discovery update was applied correctly and the deployment passed the previous
CloudWatch failure. The next attempt failed when Gateway creation automatically
created its workload identity. BuildPolicy covered the shared parent directory and
Harness identities, but omitted
`workload-identity-directory/default/workload-identity/revertguard-tools-*`.
Rollback is complete and the exact 12-resource imported baseline is preserved.
Application login and cloud recovery remain unavailable; no model was invoked.

The owner applied this correction:

`/path/to/revertguard/.cloud-build/application-recovery/RevertGuardIdentity-gateway-identity-v8.template.json`

SHA-256: `cd10ac823809f151293580d7cd3096bfd2e0abe34c65f2aa719c340d40f37dce`.
It changes **BuildPolicy only**, with **Replacement False**. The existing deployment
principal, runtime boundary and trust remain unchanged. The new build scope manages
only workload identities under the RevertGuard Gateway prefix in this account and
us-east-1. The shared directory grant still permits only identity creation, without
directory management. The correction includes identity cleanup required by the
Gateway provider as well as creation. Harness identity scopes are preserved.

To fit the managed-policy quota, the update removes global DescribeType, ListExports,
ListStacks and GetTemplateSummary grants. Normal stack operations remain limited to
RevertGuardDev. This deployment uses no cross-stack imports, CDK resource import,
hotswap, refactor or asset garbage collection; import/schema inspection uses owner
read-only access. The build policy is **6,078 characters**, or **6,134** with the
longest supported bindings. **29 local IAM tests**, AWS syntax/template validation,
**153/153 document simulations** and **23/23 combined identity/boundary simulations**
pass. The latter reproduce denial on the actual failed Gateway identity ARN before
the correction and allow it afterward, while retaining foreign-name/account/region
denials and Harness access. They are document checks, not service-creation proof.

The application assembly is unchanged from the 19-test infrastructure review and
strict synthesis. Its template SHA-256 remains
`4d9e4c235a0a0f9559edf49e0241db0064219172cc9cc3db4d3c8f58bb9ced50`.
The live owner policies are **BuildPolicy v8 / RuntimeBoundary v3**, exactly matching
the manually uploaded file. The agent made no owner IAM writes. New evidence is
`gateway-identity-review.json`, `gateway-identity-owner-review.json`,
`gateway-identity-permission-validation.json`, `gateway-identity-combined-simulations.json`
and `gateway-identity-live-verification.json` in the recovery folder.
Current deployment log: `gateway-identity-full-deployment.log`.

AWS documents automatic Gateway identities in
[Understanding workload identities](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/understanding-agent-identities.html)
and the parent/child resource requirements in the
[AgentCore authorization reference](https://docs.aws.amazon.com/service-authorization/latest/reference/list_bedrock-agentcore.html).

## Earlier log discovery correction — applied and verified

The owner-applied log discovery correction is live and verified: **BuildPolicy v7 /
RuntimeBoundary v3**, unchanged deployment trust, attachments and one-hour sessions.
The restricted deployment identity can now perform the actual log discovery call.
Six retained encrypted log groups were imported successfully; drift detection reports
**IN_SYNC** for all 11 supported resources (the Cognito pool is checked directly).
The reviewed full diff adds **69 resources**, with no modifications or removals to
the 12 reused resources. That deployment passed log discovery and then encountered
the Gateway identity scope described above. Application login and real cloud recovery
remain unverified; no paid model has been invoked.

The owner manually applied this exact correction:

`/path/to/revertguard/.cloud-build/application-recovery/RevertGuardIdentity-log-discovery-v7.template.json`

SHA-256: `0c4bd31409a68d7465d82c8c286dc7e535b428709f067cfe11d99291ee78b96b`.
A live structural comparison confirms **BuildPolicy and RuntimeBoundary are the only
changed resources**. The update grants `logs:DescribeLogGroups` on `*`, conditioned on
`aws:RequestedRegion=us-east-1`. It also restricts the existing build metadata discovery
statement to that region. Log-data access remains scoped to project resources; trust,
role attachments, the development-alias write restriction and all other template
content are unchanged. The reviewed preview showed **Modify BuildPolicy and
RuntimeBoundary only**, both **Replacement False**. DeploymentPrincipalArn remains
the existing revertguard-operator user.

The build policy is **6,076 characters** (6,132 with maximum-length bindings), and the
runtime boundary is **4,592**. **26 IAM tests, 19 infrastructure checks**, strict
synthesis, AWS template validation, **139/139 document permission simulations** and
**8/8 combined identity/boundary simulations** pass. The current actual CloudFormation
principal is denied the metadata read; the proposed documents allow it only in the
deployment region. Access Analyzer reports zero errors, with the pre-existing resource-tag support
suggestion retained for review. AWS always supplies the requested-region context;
the simulations explicitly test the deployment and foreign regions. These document
checks do not establish actual service acceptance. The application assembly changes
only HarnessRoleDefaultPolicy relative to the prior logging correction and retains
all 81 logical resources. Its template SHA-256 is
`4d9e4c235a0a0f9559edf49e0241db0064219172cc9cc3db4d3c8f58bb9ced50`.

The preserved baseline contains the existing key, empty Cognito pool, two buckets,
protected encrypted state table and seven encrypted log groups. Direct service reads
confirmed each imported group uses the same key, 14-day retention and the project tag.
The inspected change set contained exactly six imports, with no existing-resource
changes. It reached **IMPORT_COMPLETE** and its live template and physical identifiers
match the reviewed 12-resource template. The agent has made no owner IAM writes.

Evidence is under `.cloud-build/application-recovery/`: `log-discovery-owner-review.json`,
`log-discovery-permission-validation.json`, `log-discovery-rollback-inventory.json`,
`retained-logs-import-result.json` and `encrypted-logging-live-verification.json`.
Current deployment log: `log-discovery-full-deployment.log`.

## Earlier encrypted logging correction

The prior attempt stopped on CloudWatch encryption because application policies used
slash-delimited log ARNs and applied an encryption-context condition to DescribeKey.
Those application-owned policies now use colon-delimited ARNs, context-scoped crypto
operations and a separate CloudWatch metadata read on the same key. Detailed resource
policy validation reports zero findings. The protected existing state table was
imported with its index and stream intact. A reviewed staged update corrected the key
policy and created the encrypted checkout log group in place; both key and table had
Replacement False. The update and actual encrypted log write/read passed. The
Investigator also grants InvokeAgentRuntime on its exact Harness ARN as required by
InvokeHarness. That work needed no owner policy change; the subsequent metadata
discovery failure is the separate current gate above.

## Earlier Gateway correction

The latest application attempt passed API-stage creation but failed while creating
AgentCore Gateway: its service role could not read the attached policy engine.
Rollback completed. No application is available yet and no model has been invoked.

The owner has now manually applied the reviewed Gateway boundary correction.
Read-only checks confirm exact template and policy matching, **BuildPolicy v6**,
**RuntimeBoundary v2**, unchanged deployment trust and one-hour sessions. The file was
`RevertGuardIdentity-gateway-boundary-v6.template.json`, SHA-256
`57602f133bce32f503185cf1b95bc28513565c308a02eab9d773b65c1ebf24b5`.
It changed **RuntimeBoundary only**: GetPolicyEngine on RevertGuardRules engines,
and AuthorizeAction/PartiallyAuthorizeActions on those engines and the project
Gateway prefix, all limited to this account and us-east-1. It grants no policy mutation.
The boundary is 4,573 characters. The build policy and alias-write restriction stay
unchanged. The agent made no owner IAM writes.

The matching application correction adds those permissions to the Gateway role and
installs its policy before Gateway creation. Strict synthesis and **25 IAM / 17
infrastructure checks** pass. AWS syntax/template validation and **109/109 document
simulations** pass. **14/14 combined Gateway-identity/boundary simulations** demonstrate
that the previous boundary blocked the required calls, the new boundary allows them,
and unrelated engines/Gateways remain denied. These are document checks, not actual
Gateway acceptance. The new assembly has the same 81 logical resources and changes
only GatewayRoleDefaultPolicy and Gateway's dependency ordering relative to the
previous recovery assembly. All 2,834 staged asset files are unchanged.

Current assembly: `.cloud-build/application-recovery/gateway-policy-cdk.out`.
Template SHA-256:
`e4fbe1b422e3551a58f83976c05c0328ada1d2621109035a8befcb144ffcec56`.

The latest rollback actually retained two empty project buckets. Their ownership,
project tags, public-access blocks, AES256 encryption, versioning and lack of object
versions were checked directly. An import-only change set containing exactly these
two existing buckets was inspected and executed to preserve/reuse them:

| Logical resource | Physical bucket |
| --- | --- |
| `RunbooksFD782C6E` | `revertguarddev-runbooksfd782c6e-vanwomueuzl1` |
| `Website32962D0B` | `revertguarddev-website32962d0b-tta3vahsnaoe` |

The already imported key and empty Cognito pool remain unchanged. Import reached **IMPORT_COMPLETE** and drift detection reports **IN_SYNC** for the
key and both buckets; Cognito configuration was checked directly. The current diff
adds **77 resources**, with no resource modifications/removals. Deployment of the
corrected assembly is now in progress. Status/evidence is
in `bucket-import-request.json` and `bucket-import-result.json` under the recovery
folder. Earlier failed attempts reported different bucket names that did not exist;
those entries must not be confused with these verified retained buckets.

## Earlier corrections and evidence

Application deployment and actual cloud acceptance remain incomplete. No paid model
has been invoked. The owner keeps IAM setup changes manual; application recovery
uses only `revertguard-deploy` in account **123456789012**, **us-east-1**.

The first recovery-v2 owner update succeeded at 11:55 IST. The subsequent
cloudfront-v3 upload failed because it contained `arn:aws:*:*:123456789012:*`:
IAM rejected the wildcard service/vendor. CloudFormation restored the previous
policy and the identity stack reached **UPDATE_ROLLBACK_COMPLETE**. Read-only checks
confirmed the restored build policy is default version **v4**, with the unchanged
runtime boundary and deployment trust. The agent prepared the invalid file; it was
not a user login error. The rejected upload alias now ends in `.REJECTED.json.disabled`.

The user explicitly approved cleanup of the failed application stack. The exact old
record `RevertGuardDev/aa4cd970-e702-11f1-8325-12ffef540679` is now **DELETE_COMPLETE**.
Standard deletion first failed on an already-absent checkout role. Owner read access
reconfirmed that role did not exist; a subsequent restricted deletion skipped only
that logical entry. Existing Retain policies preserved the KMS key and empty pool.
No owner setup stack was deleted or changed by the agent.

## Corrected owner update — manually applied and live verified

The owner updated **RevertGuardIdentity** with this distinct file at 13:59 IST:

`/path/to/revertguard/.cloud-build/application-recovery/RevertGuardIdentity-cloudfront-v4.template.json`

SHA-256: `108c06f6ca236d2b51920c1339890fa201a9116a325189a488e4351a6dfa1bd7`.
The filename suffix is a review revision; it is separate from IAM's live policy
version numbers. A structural comparison with the restored live template confirms
**BuildPolicy is the only changed resource**. RuntimeBoundary, trust, role attachments,
session limits, parameters and all other template content are unchanged.

The correction:

- Adds `cloudfront:CreateFunction` to the existing global create statement requiring
  `project=revertguard` and the us-east-1 endpoint. CloudFront cannot scope this create
  action to a function ARN; the reviewed application supplies the required tag.
- Allows the two explicit actions `bedrock-agentcore:TagResource` and
  `cloudfront:TagResource` on fully qualified service ARNs in this account. AgentCore
  ARNs are limited to us-east-1. The request must set the project tag, and any existing
  project tag must match. No wildcard service/vendor is used.
- Removes unused `iam:UpdateRole`, the redundant GetCallerIdentity allow, and the
  nonexistent `bedrock-agentcore:GetWorkloadIdentityDirectory` action. Preserves valid
  role trust updates, runtime boundaries and required directory creation access.
- Converts one singleton policy-ARN condition list to an equivalent scalar.

The build document is **6,064 characters**, or **6,120** with maximum-length bindings,
below the 6,144 quota. **22 local IAM tests and 16 infrastructure checks pass**.
AWS Access Analyzer validation reports **zero errors** for both policy documents;
CloudFormation ValidateTemplate succeeds; **82/82 proposed-document permission
simulations pass**, including account/region/tag denials and protected owner stacks.
One Access Analyzer suggestion remains about service-specific resource-tag support
in a multi-service wildcard statement. The restrictive conditions are preserved;
actual deployment-role reads of the retained tagged KMS key and Cognito pool succeed.
These checks do not establish actual service creation or cloud runtime acceptance.

In the owner console, choose **Update stack → Replace existing template → Upload a
template file**. Keep
`DeploymentPrincipalArn=arn:aws:iam::123456789012:user/revertguard-operator`.
The update reached **UPDATE_COMPLETE**. Read-only checks confirm the exact uploaded
template, build policy **v5**, runtime boundary **v1**, trusted operator, one-hour
session limit and expected policy attachments. The agent made no owner IAM writes.

## Retained resources and rebuild

Direct service checks found that the failed checkout role and both recorded S3
buckets do not exist. CloudFormation DELETE_SKIPPED entries alone were not proof
that those resources existed. The actual retained resources are:

| Logical resource | Existing resource | Verification |
| --- | --- | --- |
| `EncryptionB687BDBB` | KMS `5a198812-d2ef-4e05-9b4d-58b295f898d4` | Enabled, rotation enabled, exact reviewed key policy and project tag |
| `Operators93109ECD` | Cognito `us-east-1_ktGJPEAO3` | Empty, required TOTP MFA, reviewed sign-in/password configuration and project tag |

The import template contains only these two original resource definitions, with
Retain policies and unchanged logical IDs. Its properties were compared with the
actual resources; provider-returned defaults are allowed in addition to the expected
properties. Read-only owner validation succeeds. Import operations use the restricted
deployment role and require an inspected change set containing only those two imports.
Import reached **IMPORT_COMPLETE** with exactly those two existing physical IDs.
KMS drift detection reports **IN_SYNC**; Cognito properties and TOTP were checked
directly because that resource type does not support CloudFormation drift detection.
The full template-only diff adds **79 resources** and modifies/removes no resource.
The reviewed application assets match all 2,834 original staged files. Deployment
of that exact reviewed assembly has started through `revertguard-deploy`.

The corrected full assembly in `.cloud-build/application-recovery/cdk.out` has SHA-256
`cec4b9a0ef70709e2b049ffca3e21279c6322bf008b2931d434e831e15af376f`.
Compared with the first reviewed application, three CDK helper Lambda layers now
start with RevertGuardDev, and the CloudFront function is named
RevertGuardDev-SpaRoutes; its generated description follows that name. These are the
only four resources with changed properties. All ten runtime roles keep their path
and exact permissions boundary. The reviewed foundation IDs, budget and ten-lifetime-
investigation allowance remain the deployment values.

## Evidence and remaining gates

Evidence under `.cloud-build/application-recovery/` includes
`cloudfront-update-failure.json`, `explicit-service-owner-review.json`,
`explicit-service-syntax-validation.json`, `explicit-service-permission-validation.json`,
`stack-cleanup-request.json`, `import-preflight.json` and `import-request.json`.
The old simulation-only cloudfront-v3 results are historical evidence: simulation
had accepted a document that actual IAM rejected, so they are not syntax proof.

After successful resource reuse, review the full diff,
deploy through `revertguard-deploy`, verify service readiness and authentication,
then create the intended application operator and perform real cloud acceptance.
No simulator result substitutes for those gates. No model has yet been invoked.

References: [CloudFront authorization](https://docs.aws.amazon.com/service-authorization/latest/reference/list_cloudfront.html),
[CloudFormation import](https://docs.aws.amazon.com/AWSCloudFormation/latest/UserGuide/resource-import-existing-stack.html),
[DeleteStack retention](https://docs.aws.amazon.com/AWSCloudFormation/latest/APIReference/API_DeleteStack.html),
[permission-free GetCallerIdentity](https://docs.aws.amazon.com/STS/latest/APIReference/API_GetCallerIdentity.html).
