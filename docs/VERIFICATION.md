# Local verification

> Public source note: historical account identifiers, operator identity and personal paths below use placeholders. Original private verification records remain in ignored build artifacts.

Original simulator baseline verified on 22 November 2026. The baseline below concerns
the local simulator. The AWS implementation and access status are recorded separately
at the end of this document.

| Check | Result |
| --- | --- |
| TypeScript type check and production build | Passed |
| Frontend tests | 26 passed, including 18 UI characterization cases and 5 session regressions |
| Python service and API tests | 54 passed, including 11 API characterization cases and 6 review regressions |
| Chromium workflow tests | 18 passed: 16 development-browser cases and 2 built-preview cases |
| Dedicated characterization suite | 29 passed: 11 API recordings and 18 UI snapshots |
| Accessibility | No axe violations in the tested overview, workspace and recovery states |
| Mobile layout | Overview, workspace and proposal fit 320, 375, 390, 430 and 768 pixel widths |
| Local adversarial prompt fixtures | 8 of 8 passed |
| Python lint and format | Passed |
| Frontend format | Passed |
| OpenAPI and generated TypeScript contract | Generated successfully |
| Dependency audit | npm and pip-audit reported no known vulnerabilities |

The successful recovery test executed three Python checkout fixture checks: checkout
success, quantity pricing and response contract. The approval tests separately exercise
expiry, ownership, single use, retries, concurrent execution and stale deployment state.
The prompt fixtures only demonstrate deterministic local request screening.

The complete automated test count is 98: 26 frontend, 54 Python and 18 browser tests.
The characterization cases capture current behavior with controlled time and IDs.
A deliberate change from three recorded health checks to two was rejected by both
the API and UI comparisons. The original recording was restored and the full suite
passed. See [Characterization tests](CHARACTERIZATION.md) for the inventory and commands.

All three review findings have regression coverage. Expired sessions clear private
cached data and can reconnect without reloading; delayed older responses cannot
replace a newer session, and successful re-entry clears stale authentication errors.
Dashboard totals include owned incidents beyond the 100-row history limit and refresh
expired or stale pending proposals. Both preview origins on port 4173 permit the
operator workflow, and the built application restores sessions and completes recovery.
The new failure cases were reproduced before their fixes. The 29 characterization
baselines pass without updates, and regenerated API contracts match the existing files.

The mobile checks use Chromium touch emulation, including the complete recovery flow
at 390 × 844. They verify navigation, touch button size and form text size.
Mobile accessibility checks pass on pending and recovered workspace states.
The results do not constitute testing on a physical phone or Safari.

The scroll regression reproduces the former sticky-card overlap, then verifies that
Recovery proposal, Deployment and Recent incidents remain separated at 1280, 844 and
390 pixel widths after scrolling. The recovery cards now follow normal document flow.

The product UI contains only Overview and Workspace. Implementation notes, reports,
scenario controls and failure drills remain outside the user-facing screens. Backend
controls are still exercised through API tests. Each browser run uses its own temporary
database so test incidents do not appear in the normal development workspace.

Coverage percentage was not measured. Pytest emits one upstream deprecation warning
about Starlette's use of httpx in its test client; all tests pass.

Saved evidence:

- [Evaluation results](../artifacts/local-evaluation.json)
- [Captured local recovery](../artifacts/local-replay.json)
- [Demo screenshot](../artifacts/screenshots/demo.png)
- [Recovered workspace screenshot](../artifacts/screenshots/workspace.png)
- [Mobile demo screenshot](../artifacts/screenshots/mobile-demo.png)
- [Mobile workspace screenshot](../artifacts/screenshots/mobile-workspace.png)
- [Card spacing while scrolling](../artifacts/screenshots/scroll-layout.png)
- [Built-preview recovery](../artifacts/screenshots/preview-workspace.png)

Run `npm run check`, `npm run format:check`, `npm run evaluate` and `npm run test:e2e`
to repeat the checks. Browser tests start and stop their own local servers. Normal
development uses `npm run dev` at http://127.0.0.1:5187, with the API on port 8187.
After the production build, `npx playwright test --config playwright.preview.config.ts`
checks the built preview on port 4173. `npm run test:preview` also performs that build
when running the preview suite on its own.

Bedrock model behavior, Guardrails, Cognito, AgentCore, IAM, DynamoDB transactions and
real Lambda recovery require separate verification during the authorized AWS stage.

## AWS implementation verification — 22 November 2026

Local checks pass for the new cloud implementation. The current full test inventory is
**198 tests: 129 Python, 36 frontend, 15 infrastructure assertions and 18 Chromium
browser tests**. The 29 original characterization cases pass without baseline updates.
The eight separate deterministic adversarial fixtures also pass and remain explicitly local.

- Cloud backend tests: 59 passed, using Moto, mocked harness streams and synthetic API
  Gateway events. They exercise authorization, ownership, transactional outbox, run
  allowance, conditional writes, idempotency, expiry during control checks, stale
  revisions, weighted aliases, duplicate jobs and uncertain post-write verification.
- Cloud backend line coverage: 87%. Proposal validation and Guardrails wrapper modules
  have 100% statement coverage. Coverage does not establish AWS target acceptance.
- Infrastructure type checking, all 15 resource/permission assertions and strict CDK
  synthesis pass. The native managed harness, fixed model/tools, fail-closed hooks,
  JWT routes, private hosting, durable queues and budget configuration are synthesized.
- Linux ARM64 Lambda packaging succeeds with locked dependency hashes. The packaged
  Python source matches all 21 application source files. Packaging stages dependencies
  before replacing an existing package, preserving it if dependency installation fails.
- Frontend/build, Python lint/format, frontend/infrastructure formatting and API contract
  generation pass. Development and production-preview browser suites pass, including
  mobile recovery, scrolling and accessibility. npm audit and pip-audit report no known
  dependency vulnerabilities; the unpublished local project itself is not a PyPI audit target.

AWS access: the official, signed AWS CLI v2 was installed in `.tools/aws`. Browser login
configured the `revertguard` profile as root. Read-only STS preflight and deployment-role
discovery were performed. Preflight refuses root deployment. Automatic approval review
rejected creation of a persistent role with `AdministratorAccess`; **the command never
executed and no role was created**. The user requested restricted permissions instead;
the administrator script was removed and the replacement is documented in
[AWS-DEPLOYER-PLAN.md](AWS-DEPLOYER-PLAN.md).

Restricted IAM preparation:

- Sixteen additional Python cases check policy size, invalid bindings, mandatory role
  boundaries, scoped `PassRole`, non-root principal selection, foundation separation,
  and removal of the default CDK administrator fallback. Four additional infrastructure
  assertions cover every generated role, foundation imports, the dedicated qualifier
  and event-source mapping authorization. These are included in the 198 total.
- **40/40 read-only AWS IAM SimulateCustomPolicy cases passed** against the prepared
  boundaries. Cases include missing/wrong boundaries, administrator attachment,
  unrelated resources, another region, production aliases, role passing and deletion
  of the shared AgentCore identity directory. The simulator uses fictional resource
  IDs and a hypothetical identity; no permission was attached to an actual role.
- **3/3 setup templates passed AWS CloudFormation ValidateTemplate**: restricted
  identity, foundation and bootstrap. Validation creates no stacks and does not prove
  that the resources can be deployed with these permissions.
- Generated files are in `.cloud-build/restricted-iam/`. The original unbound build
  policy is 5,626 compact characters and runtime boundary is
  4,128. The prepared policy with verified foundation IDs is 6,007 characters, below
  the 6,144 limit. The manifest records verified live identity bindings and the
  owner-applied identity, foundation, binding update and bootstrap components.
- All bootstrap roles require the build boundary. Asset encryption uses S3-managed
  AES256, avoiding unrelated KMS-key permissions. Every application/helper role uses
  the runtime path and boundary. These preparation checks created no IAM objects.

The root profile can perform read-only validation, but AWS does not allow root to
assume roles. The deployment trust therefore requires a selected existing IAM user
or Identity Center role; it no longer proposes root as the role's caller.

The owner subsequently created `revertguard-operator`, assigned passkey MFA and
completed its password change/console sign-in. Browser-based CLI login now succeeds
under the separate `revertguard-operator` profile. Both CLI and Python SDK STS checks
returned `arn:aws:iam::123456789012:user/revertguard-operator` in the expected account.
The selected principal is recorded in the local `identity.parameters.json`; the
login verification report contains identity metadata only, with no credentials.
The local `revertguard-deploy` profile points to the selected project role, sources
`revertguard-operator`, uses `us-east-1`, and requests one-hour sessions. Its settings
were verified locally.
The owner selected **Keep setup manual** for the identity, foundation and bootstrap
stacks. These changes were not applied by the agent.

The owner subsequently created **RevertGuardIdentity** manually. Read-only AWS checks
confirmed **CREATE_COMPLETE**, the exact trusted IAM user, the required build boundary,
the one-hour session limit, exact contents of both prepared policies, one attached
project policy and no unexpected inline policies. STS under `revertguard-deploy`
returned the expected assumed-role ARN. Read-only preflight passed temporary credential,
deployment identity, Nova availability, US inference-profile and native harness resource
metadata checks. These are identity/metadata checks, not application runtime acceptance.
The live identity report is `.cloud-build/restricted-iam/identity-verification.json`.

The owner then created **RevertGuardFoundation** manually; AWS reports CREATE_COMPLETE.
Read-only checks verified that the stack owns exactly the expected HTTP API and S3
origin access control, with the expected API project tag and origin signing settings.
The resulting IDs were bound into a local identity-template update. A comparison with
the live original identity template proved that only `BuildPolicy` changes, with two
additional statements for this exact API and read access to this exact origin control.
The updated template passed AWS CloudFormation ValidateTemplate and **7/7 additional
IAM SimulateCustomPolicy cases** using the verified IDs. All 16 local IAM document
tests also pass. Simulation is document evaluation, not a live permission grant;
these simulations did not apply the identity update. Evidence is stored locally in
`foundation-verification.json`, `identity.binding-change.json` and
`binding-validation.json` under `.cloud-build/restricted-iam/`.

The owner then applied the identity update manually. AWS reports **UPDATE_COMPLETE**;
the preview showed one `BuildPolicy` modification with replacement false. Read-only
IAM checks verified exact contents of the bound build policy, unchanged runtime
boundary, trusted user, one-hour session limit and policy attachments. Actual SDK
reads through `revertguard-deploy` succeeded for the exact foundation HTTP API and
origin access control. No API mutation or model invocation was used in verification.
The live reports are `binding-live-verification.json` and
`deployment-foundation-access.json` in `.cloud-build/restricted-iam/`.

The owner then created **RevertGuardToolkit** manually. Read-only AWS checks confirmed
CREATE_COMPLETE, an exact template match and all 13 reviewed parameter defaults.
All five roles have the project build boundary and a one-hour session limit; no
AdministratorAccess is attached, and the execution role has only the project managed
policy. The asset bucket blocks public access, has a non-public policy, uses AES256
encryption and enables versioning. ECR image tags are immutable and the bootstrap SSM
version is 34. Actual reads through the bounded deployment profile also passed for
SSM, the owned S3 bucket and ECR repository. The report is
`.cloud-build/restricted-iam/bootstrap-verification.json`.

A fresh Linux ARM64 package, production frontend build, all 15 infrastructure checks
and strict offline synthesis passed after bootstrap. All 21 packaged Python source
files match their sources. The account-specific assembly contains 81 resources,
including ten runtime roles with the required path and boundary. The successful CDK
template-only diff against AWS shows 81 additions and no removals or modifications;
it created no change set and uploaded no assets. This diff mode rejects parameters,
so the four deployment values are recorded separately in `parameters.json`. The first
attempt rejected those unsupported flags locally; the corrected comparison succeeded.
The review, template/asset hashes, diff and refreshed read-only metadata preflight are
under `.cloud-build/application-review/`. See
[Application deployment review](AWS-APPLICATION-REVIEW.md).

AWS application target acceptance: **NOT PERFORMED**. All three setup stacks and the
identity binding update were applied manually by the owner and are verified. The
application has not been deployed; no paid model was invoked.
Runtime IAM, Cognito, real Guardrails, native
harness traces and actual Lambda recovery must subsequently pass cloud verification.

## AWS deployment attempt and prepared recovery — 23 November 2026

The user authorized application deployment. The operator renewed browser CLI login;
the exact restricted deployment identity and metadata preflight passed. The prepared
application template, asset manifest and all staged asset hashes matched the review.
The agent deployed that assembly through `revertguard-deploy` with the reviewed
foundation IDs, approved email and ten-investigation allowance.

Asset publication succeeded, but actual CloudFormation creation exposed permission
gaps that local checks and template-only diffs had not established: generated Lambda
layer and CloudFront function names fell outside the allowed prefixes, and AgentCore
creation required an additional tagging authorization on an unassigned resource ID.
Rollback then failed on an IAM policy-detachment call for the checkout role. Final
stack state was **ROLLBACK_FAILED**. CloudFormation reported retained entries;
later direct service checks found only the KMS key and empty Cognito pool existed.
The original three setup stacks were not updated. No paid model was invoked and
the application was not available for runtime acceptance.

Prepared corrections change three layer names, one function name and its generated
description, plus the owner
`BuildPolicy` document. **18 IAM document tests and 16 infrastructure checks pass**,
including three new regression cases, and strict offline synthesis passes. A new
read-only diff confirms the four name changes. The proposed build policy is 6,064
compact characters, 6,120 with maximum-length bindings. The runtime boundary and
trust remain unchanged. The owner policy update is not applied, and its live IAM
simulation and failed-role inspection require renewed owner access.

The new review is [Deployment recovery](AWS-DEPLOYMENT-RECOVERY.md). Exact failure
events, retained resource IDs, revised files and template hashes are under
`.cloud-build/application-recovery/`. The old manual deployment helper now refuses
to rerun the superseded assembly. Application login, real Guardrails/harness behavior
and real checkout recovery remain unverified.

The owner then manually applied the recovery-v2 identity update. Read-only owner
verification confirms exact live template/policy matching, build-policy version v3,
runtime-boundary version v1 and unchanged deployment trust/session limits. Direct
service checks show the failed role and both recorded buckets are absent; only the
KMS key and an empty Cognito pool exist. The original rollback inventory was not
sufficient proof that every retained entry existed.

On the verified live policy, **51/52** document simulations pass. The failure shows
that CloudFront CreateFunction requires a global tagged-create grant, which a
function-name ARN cannot provide. A follow-up BuildPolicy-only correction is prepared
as `RevertGuardIdentity-cloudfront-v3.template.json`. **81/81** read-only AWS simulations
pass against that proposed policy, along with **20 IAM document tests and 16
infrastructure checks**. Actual IAM subsequently rejected the ARN's wildcard service
segment and CloudFormation restored the previous policy. Those simulation results
were not syntax proof. No model was invoked.

The corrected cloudfront-v4 document uses two explicit service ARNs and omits a
nonexistent AgentCore directory read action. **22 local IAM tests and 16 infrastructure
checks pass**. AWS Access Analyzer reports **zero errors** on both policies, with one
resource-tag support suggestion preserved for review. CloudFormation template
validation and **82/82 proposed-document IAM simulations** pass. The owner manually
applied that file at 13:59 IST. Read-only verification confirms UPDATE_COMPLETE,
exact uploaded template and both policy documents, build version v5, runtime version
v1, exact trusted operator, one-hour sessions and expected bounded attachments.

The user explicitly approved failed-stack cleanup. The old record reached
DELETE_COMPLETE after skipping only a role reconfirmed absent. The existing key and
empty pool were adopted into a new RevertGuardDev record using a reviewed two-import
change set. IMPORT_COMPLETE, exact physical IDs, KMS drift IN_SYNC, required TOTP and
the pool configuration were verified. No resource was duplicated. The following full
template diff adds 79 resources with no resource modifications/removals; all 2,834
staged asset files match the original review. The corrected application deployment
has now started through the restricted role. Cloud runtime acceptance is still pending.

That rebuild failed on `apigateway:TagResource` for the exact approved API stage
collection. Rollback reached UPDATE_ROLLBACK_COMPLETE and restored the two-resource
baseline. Direct owner checks confirm both newly recorded retained bucket names do
not exist. A read-only audit inspected all 32 CloudFormation provider schemas and
confirmed the stage tagging requirements. Optional provider features absent from
the template were not granted. The api-stage-v5 correction changes only the API
statement to full management on the same two exact API resource patterns. AWS syntax
and template validation, **90/90 simulations**, and **24 local IAM checks** pass.
The user reported completion, but exact live comparison still showed the previous
cloudfront-v4 document; the deployment retry was held pending the actual new upload.

The owner subsequently applied api-stage-v5 correctly. Exact live checks confirm
BuildPolicy v6 and unchanged RuntimeBoundary v1 and trust. The next attempt passed
the API stage but failed because the Gateway service role lacked policy-engine read
and evaluation permissions. Rollback completed. The owner then applied the reviewed
gateway-boundary-v6 correction manually; live checks confirm BuildPolicy v6,
RuntimeBoundary v2 and unchanged deployment trust. Only three project-scoped
read/evaluation actions were added to the runtime boundary, with no policy mutation.

The application now grants these permissions to the Gateway role and requires policy
installation before Gateway creation. **25 IAM tests, 17 infrastructure checks** and
strict synthesis pass. AWS syntax and template validation, **109/109 document
simulations** and **14/14 combined identity/boundary simulations** pass. All 2,834
staged assets match the preceding reviewed assembly. This attempt actually retained
two empty private S3 buckets; direct checks confirmed their identifiers and settings.
An inspected import-only change set is reusing them with the existing key and pool.
No model has been invoked and actual cloud runtime acceptance remains pending.

The following attempt exposed incorrect slash-delimited CloudWatch ARNs and a KMS
DescribeKey grant with an unsupported encryption-context condition. Those application
policies were corrected and validated with zero Access Analyzer findings. The
retained protected DynamoDB table was imported without changing its key, index or
stream. A staged in-place update corrected the existing key policy and created the
encrypted checkout log group. Actual synthetic log write and read through
`revertguard-deploy` passed. The full deployment then failed on CloudFormation's
`logs:DescribeLogGroups` metadata lookup and rolled back successfully to six managed
resources. Six more retained log groups have been verified directly and prepared for
reuse; their import has not been submitted.

The reviewed `RevertGuardIdentity-log-discovery-v7.template.json` correction changes
only BuildPolicy and RuntimeBoundary. It grants global-resource log-group discovery
in us-east-1, preserves scoped log-data access, and narrows the existing build metadata
statement to the same region. The build policy is 6,076 characters (6,132 with the
longest supported bindings), and the runtime boundary is 4,592. **26 IAM tests, 19
infrastructure checks**, strict synthesis, AWS template validation and **139/139
document simulations** pass. Access Analyzer reports zero errors and the existing
resource-tag support suggestion. The live owner policies remain BuildPolicy v6 /
RuntimeBoundary v2 until the user applies this next update manually. No owner IAM
mutation or paid model invocation was performed by the agent. Application readiness,
authenticated login and real cloud recovery remain unverified.

The owner subsequently applied log-discovery-v7. Exact read-only checks confirm
**BuildPolicy v7 / RuntimeBoundary v3**, unchanged deployment trust/attachments/session
limits, actual restricted-role log discovery success, and an allowed CloudFormation
metadata read only in us-east-1. The inspected six-import change set completed, reusing
the retained encrypted groups without modifying the original six resource definitions.
Post-import drift is **IN_SYNC** for all 11 supported resources. The reviewed application
diff adds **69 resources** and changes/removes none of the 12 reused resources. Deployment
of that exact synthesized assembly has resumed through `revertguard-deploy`.

That attempt passed CloudWatch discovery but failed on Gateway's automatically
created workload identity. The build policy allowed the shared parent and Harness
identity namespace, but omitted the Gateway identity child ARN. Rollback preserved
the exact 12-resource baseline. The reviewed gateway-identity-v8 correction changes
**BuildPolicy only**, adding this account's us-east-1 RevertGuard Gateway identity
prefix while leaving RuntimeBoundary and trust unchanged. It removes unused global
CloudFormation metadata grants to fit the policy quota: 6,078 actual characters,
6,134 with maximum supported bindings. Scoped application-stack operations remain.
**29 IAM tests, 153/153 document simulations and 23/23 combined identity/boundary
simulations** pass, with zero AWS syntax errors and successful template validation.
The combined cases cover the actual failed ARN, its required parent, preserved
Harness identities and foreign-name/account/region denials. The 19-test reviewed
application assembly is unchanged. The next owner upload remains manual; actual
Gateway acceptance and application readiness remain unverified. No model was invoked.

The owner applied gateway-identity-v8 successfully. Live checks confirm exact template
and policy matching, **BuildPolicy v8 / RuntimeBoundary v3**, unchanged trust and role
attachments, allowed Gateway identity creation for the CloudFormation principal,
actual restricted log discovery, and a successful application-scoped template-summary
read after removing the global metadata grant. The reviewed diff remains the same
69 additions, with no modifications or removals. Deployment has resumed; actual native
service readiness and authenticated recovery are still pending.

Gateway and its Lambda tool target subsequently created successfully. The next failure
was Lambda event-source mapping tagging; rollback exposed the paired parent permission
needed to delete a workload identity. The final event-mapping-v9 correction separates
function-scoped mapping lifecycle operations from ownership-tag authorization and
completes the parent/child identity lifecycle checks. The owner applied it manually;
exact live verification confirms **BuildPolicy v9 / RuntimeBoundary v3**, unchanged
deployment trust and live role permission checks. **32 IAM tests, 19 infrastructure
checks**, strict synthesis, AWS syntax/template validation, **214/214 document simulations**
and **16/16 paired-resource cases** pass. The application adds ownership tags to its
three planned mappings; all other resource definitions are unchanged.

The failed target-free Gateway required restoration of its deleted service-role
reference for cleanup. The exact app role was temporarily recreated with no identity
policies, its runtime boundary and exact Gateway/account trust. Gateway deletion was
verified, then the empty role was removed. All 12 baseline resources remain preserved.
The reviewed application diff still adds 69 resources and modifies/removes none.
Deployment has resumed. Native service readiness, authenticated login and recovery
remain pending, and no paid model has been invoked.


The event-mapping-v9 file was applied exactly: BuildPolicy v9 / RuntimeBoundary v3.
That cloud deployment created Gateway, its target, Outbox mapping and all three
Cedar policies successfully. Harness creation failed its required
CreateAgentRuntimeEndpoint authorization; the failed runtime creation request's
project tag is confirmed by filtered CloudTrail metadata. Rollback is complete.
All 12 baseline resources are directly verified intact, and the failed Harness,
Gateway and mapping are directly verified absent. The mapping cleanup errors were
missing-resource lookup authorization failures; no orphan deletion is needed.

The runtime-endpoint-v10 correction changes BuildPolicy only. It adds the endpoint
creation dependency under existing required project request-tag and regional checks,
plus regional GetEventSourceMapping metadata lookup for missing-resource polling.
Mapping writes remain constrained by FunctionArn; runtime boundary, trust and
sessions are unchanged. Role tag action compaction matches exactly TagRole and
UntagRole in the installed SDK. The build policy is 6,078 characters, or 6,134 with
maximum-length bindings. All 35 local IAM tests, 233/233 AWS document simulations,
38/38 combined identity/boundary simulations, and syntax/template validation pass.
Actual prior CloudFormation-principal simulations reproduce both missing permissions.
The same previously reviewed application assembly is retained, SHA-256
a522524fc9a0ed6f1f72b2c9cc709ad8736a7588de77209fbdde59a2da161ae7.
Owner upload awaits manual action. No owner IAM write or model invocation was made
by the agent. App readiness, login invitation and real recovery remain unverified.


The owner applied runtime-endpoint-v10 exactly: BuildPolicy v10 / RuntimeBoundary
v3 and unchanged deployment trust/attachments/sessions. The restricted profile's
missing-mapping read actually returns ResourceNotFound. The subsequent deployment
passed endpoint authorization and failed application Harness role validation.
CloudTrail confirms the managed runtime name harness_RevertGuard_Investigator,
while the execution role trusts only the Harness source ARN.

The application role trust now also covers its corresponding runtime ARN prefix,
with the same exact source account and region; the Harness prefix is narrowed to
RevertGuard_Investigator. No execution policy or boundary changes. Only
HarnessRoleB55BF37F differs from the previous 81-resource assembly. All 20
infrastructure checks, strict synthesis, formatting and AWS trust validation pass
with zero Access Analyzer findings. New assembly SHA-256:
c82d98e4e622e2c359dc63a6f1bad5226ace88260faf30aec76b41684a9b9944.
Rebuild awaits rollback cleanup. No owner IAM write or model invocation by the
agent. Actual native readiness and authenticated recovery remain pending.


The corrected Harness execution-role trust passed actual runtime role validation.
The next native creation failure is the missing standard account service-linked role
AWSServiceRoleForBedrockAgentCoreRuntimeIdentity. Owner read-only GetRole confirms
NoSuchEntity. All five documented AgentCore service-role categories were reviewed;
PUBLIC networking, Lambda MCP and the absence of private identity providers/capacity
providers require only Runtime Identity here.

The validated runtime-identity-v11 owner template adds only AgentCoreRuntimeIdentity
(AWS::IAM::ServiceLinkedRole), retained, with the exact AWS service principal and no
custom suffix or policies. All existing resources, BuildPolicy v10, RuntimeBoundary
v3 and deployment trust are unchanged. Builder service-role management stays denied.
All 36 local IAM tests and AWS template validation pass. File SHA-256:
d31b61e6d7db26be553e557d913779e972ebc9be105b4c2e40fae3b2987eb822.
Application assembly remains c82d98e4...9944, pending manual owner prerequisite and
rollback cleanup. Read-only actual model metadata is available/authorized, and actual
Cognito preflight confirms TOTP/admin-only login setup with zero users. No invitation
or model invocation occurred, and the agent made no owner IAM writes.


The owner applied runtime-identity-v11 manually and exact live verification passed:
UPDATE_COMPLETE, matching four-resource template, standard service-role path, exact
Runtime Identity service principal and the AWS-managed Runtime Identity policy.
BuildPolicy stays v10, RuntimeBoundary stays v3, and deployment trust/attachments/
session duration are unchanged. The reviewed diff still adds 69 resources with no
changes/removals to the 12 preserved resources. Deployment resumed from the same
c82d98e4...9944 application assembly through revertguard-deploy. Actual application
readiness, login and authenticated recovery remain pending; model invocations zero.


The owner-applied Runtime Identity role is verified and the native Harness/runtime
created successfully. Full deployment then hit AlreadyExists because AgentCore
automatically created its runtime log group before the duplicate CFN declaration.
The revised assembly removes that unowned declaration, preserving all 12 baseline
resources and altering only WebConfig dependency lists. Full diff: 68 additions,
no modifications/removals. SHA-256:
d091b78e748021b2bbbe415aafa81c7bc2c93dfe084d285ff00f807f4971b83e.

The deployment command now checks the reviewed deployment identity first, then
configures/verifies the existing service-owned runtime group's project KMS key and
14-day retention after CFN succeeds. No group create/delete or IAM changes. The
readiness gate requires those log settings. All 21 infrastructure tests, 8 deployment
tests, strict synthesis and format/lint checks pass. Actual AWS metadata writes and
reads verified the old runtime group is encrypted with the retained project key and
retained 14 days. Model calls remain zero and authenticated recovery is unverified.


Actual cloud deployment succeeded (UPDATE_COMPLETE), with native runtime logging
verified against the retained project KMS key and 14-day retention. Actual readiness
checks pass: READY Harness/runtime/Gateway/target, ACTIVE engine/three Cedar policies,
three fixed read tools, ten bounded roles, required Cognito TOTP/admin-only/public
code flow, cloud website/config/health and unauthenticated session 401. The public
sign-in form responds 200. Website: https://d2djp5uky1a2hf.cloudfront.net
Cognito accepted the approved operator invitation and operators-group membership is
verified. Private password/TOTP/sign-in is pending. No password, MFA secret, cookie
or token read/logged. Model invocations zero; authenticated recovery not performed.


The actual checkout-dev baseline also passes all three Lambda probes: checkout,
pricing and contract each return HTTP 200/healthy on the approved published version
8 through the dev alias. Evidence: healthy-sandbox-baseline.json. No alias was
changed and no failure was staged. The operator is completing password and TOTP
setup privately. Authenticated investigation, approval and recovery remain pending;
model invocations are still zero.

The operator subsequently confirmed the signed-in dashboard after completing the
private password/authenticator steps. The actual recovery fixture is now staged:
checkout, pricing and contract each fail on development version 9 and pass on
approved immutable version 8. Healthy `$LATEST` code is restored and three matching
pricing-error log events are present. Evidence: live-recovery-fixture-stage.json.

Actual API logs exposed GetAlias denial on the sandbox function ARN. The four app
roles previously granted that read on the qualified alias ARN. The reviewed fix
changes only those four metadata-read resources. All 22 infrastructure tests,
strict synthesis, formatting, 32 effective IAM checks and four live installed-policy
checks pass. Deployment is UPDATE_COMPLETE, exact template matches review, the
fixture alias/revision is preserved, and native encrypted logging/retention remains
verified without metadata writes. Current assembly: alias-read-cdk.out; SHA-256:
f6c1f568b7bc2bc9f3faeb385057504736122c25723038394ba988800dd7213c.
No owner policy, runtime boundary or deployment trust changed. Authenticated incident
creation, real model recommendation, approval and executed recovery are still pending.

Actual authenticated incident e3a76652ae8142d8bf6aaee3f5786138 was then created and
processed by the worker. It stopped before the model because the approved runbook
matched a denied operational topic. Standalone reproduction identified the exact
category. A wording-only update failed four positive cases (10/14 passed); that
failure is preserved in guardrail-topics-live-evaluation.json.

The deployed screening split keeps the four-topic request guardrail on incoming
descriptions and uses a separate content guardrail for evidence, tool results,
invocation context and recommendations. Both retain all six content strengths and
three PII BLOCK rules; content also retains privilege/credential topics. The request
guardrail is mandatory and its denial/outage stops before evidence/model calls.
Approval and execution code is byte-for-byte unchanged.

108 cloud-backend tests, 24 infrastructure tests, ARM64 packaging, strict synthesis,
lint and formatting pass. Actual deployment is UPDATE_COMPLETE and the live template
matches the reviewed screening-split-cdk.out assembly (SHA-256
fdc0c25a4f874c0213af53de18411173cc6a2010459260b550c2934ec0c948b6).
18/18 fixed live stage-screening cases and 20 live IAM policy simulations pass.
Native model enforcement and four Lambda guardrail pins are verified. Three fresh
version-9 probes produced the expected errors; their complete invocation context
passes content screening. These checks perform no managed-model invocation,
approval or alias write. Real recommendation, authenticated approval and recovery
remain pending a new operator-submitted investigation. Owner IAM writes remain zero.

The second authenticated incident, 3e08a6296a6841cb87766888a44422a9, then reached
the native Harness, successfully used all three read tools and returned a schema-
valid rollback recommendation for version 8 with all three evidence IDs. Encrypted
trace metadata shows one Harness invocation and two Bedrock response turns ending
in tool_use and end_turn. The worker rejected the final JSON Markdown fence before
proposal creation. The failed record is preserved; it was not replayed or edited.

The parser correction accepts only raw strict JSON or one complete JSON/unlabelled
fence covering the entire response. Exact recorded-response replay and all 118
cloud-backend tests pass, including rejection of extra prose, multiple/incomplete
blocks, unknown fields, incorrect types and incomplete streams. Ruff checks,
ARM64 packaging and strict synthesis pass. The deployed fenced-response-cdk.out
template (SHA-256
86f693fd90a4f38df4d10410f43f6494281fb768f4ab0039f3d0476c1fb695b8) changes only
six Lambda code assets. The live template, reviewed ZIP parser and all six live
CodeSha256 values match; all updates are Successful and public cloud health is 200.
Three fresh failing probes and full-context content screening pass after deployment.
This verification performs no new model invocation, approval or alias write. Exact
paid token/cost totals are not established. A new stored proposal, authenticated
approval and actual recovery remain pending.

The third authenticated incident, 432276ba55e147c7b6ec69050956a777, then stored a
real managed proposal. Exact owner, dev target, versions 9 to 8, original alias
revision, three evidence IDs, runbook, expiry and action hash were independently
verified. Its usage record reports 8,680 input and 172 output tokens. The operator
approved through the signed-in UI, and the immutable decision was consumed once.
CloudTrail UpdateAlias20150331 records AccessDenied on the unqualified development
function ARN; the alias/revision stayed unchanged, and the lock was released.

The reviewed correction changes only the executor's UpdateAlias resource to the
dedicated development function ARN and the corresponding owner runtime-boundary
grant. IAM does not provide alias-name conditions for UpdateAlias; configuration
and the controller enforce dev. Owner v12 changes only RuntimeBoundary, with no
replacement, and has no Access Analyzer findings. BuildPolicy and trust are unchanged.
Both stacks are UPDATE_COMPLETE, both templates match review, installed policy
versions are BuildPolicy v10/RuntimeBoundary v4, and all 20 effective IAM cases pass.
Application assembly alias-update-cdk.out SHA-256:
a570473c71097177e4aca1884ffdc05ccaf6a6e226b63eaee32dd9d6c22f8aa3.
All 120 backend tests and 24 infrastructure checks pass. Added decision/execution
tests reject prod even with consistent hashes. Runtime implementation and its
single-use/expiry/revision checks are unchanged. Fresh evidence/content screening
pass. No approval, failed job or budget counter was reset; actual recovery awaits
a new operator-submitted proposal and approval.

The fourth incident, 3619b42a7bed4e878ed9cac87924dcb8, was created at 16:00:03 UTC,
proposed at 16:00:29 and approved at 16:00:33. Its decision was consumed once.
CloudTrail records one successful executor UpdateAlias20150331 call at 16:00:37:
dev to version 8, with approved RevisionId d81e8cb3-f857-4883-b363-87fd45c8ef72.
The new revision is e64ad11c-d6e1-4d7e-822a-3cd6476c19e3. Immediate health calls
still executed version 9 and kept the app in needs_review. Independent AWS probes
later verify all three business/health checks on version 8 and a stable revision.

Authenticated read-only reconciliation is deployed. It requires a completed
execution, exactly bound consumed approval, owner/scope/hash validation and three
fresh checks on a stable approved-version alias. It preserves initial_execution
and the original audit events, adds a verification event conditionally, and never
redispatches an alias update or model call. Unknown outcomes without execution
results remain for manual review. All 135 cloud-backend tests, 24 infrastructure
checks, strict synthesis, ARM64 packaging and lint/format checks pass.
The reviewed reconciliation-cdk.out SHA-256 is
69439b55180f1afa1fb9c49c0bfe38cf7f3d79f22c450ce7995b8c7bcc9094ed.
The live template, downloaded source and all six installed code hashes match;
public cloud health is 200. IAM/guardrails/model limits/dispatch are unchanged.
Physical recovery is verified. The user's authenticated refresh reconciled the
existing incident to verified at 16:44:07 UTC: three version-8 checks pass, the
initial zero-pass execution and earlier audit events are preserved, the decision
remains consumed once and the target lock is absent. The investigation counter
remains four. The user's screenshot confirms Healthy, v8, Recoveries 1 and
Awaiting approval 0. Final live AWS target acceptance: VERIFIED.
Evidence: .cloud-build/application-recovery/cloud-recovery-acceptance.json and
live-recovery-observation.json. No additional model call, alias update or direct
workflow-record mutation was performed by the verifier.
