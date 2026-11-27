# AWS setup and deployment

RevertGuard runs as a deterministic local simulator by default. Cloud mode is a
separate implementation using Cognito, API Gateway, Lambda, DynamoDB, SQS, Bedrock
Guardrails and the native AgentCore managed harness. Local and SDK-mocked tests do
not establish live AWS authorization or model behavior.

The selected checkout-dev deployment has recorded live recovery acceptance and five
deployed request-screening observations. See the [current release record](DASHBOARD-RELEASE-2026-11-27.md)
and [automatic recovery record](DELIVERY-2026-11-26.md). Other applications require
their own reviewed connection and live acceptance.

## Verify locally first

Install the locked dependencies and run:

```sh
npm run check
npm run format:check
npm run proof:check
npm run evaluate
npm run test:e2e
npm run test:preview
npm run cloud:build
npm run cloud:check
npm run cloud:synth
```

Packaging installs hash-locked Linux ARM64 wheels in ignored `.cloud-build/backend`.
Infrastructure assertions and strict synthesis run without AWS credentials or account
lookups. These commands do not deploy, create cloud investigations or invoke models.

## Review account setup

Start this stage only for an explicitly selected AWS account and approved development
resources. Keep passwords, MFA, cookies and tokens private. Do not put credentials in
the repository or ask an operator to paste access keys into the application.

Generate the existing restricted setup plan with the selected account ID:

```sh
npm run cloud:iam:prepare -- --account YOUR_AWS_ACCOUNT_ID
```

Review the generated manifest, principal binding, identity, foundation and toolkit
templates under `.cloud-build/restricted-iam`. The account owner applies owner IAM
setup manually. Use the reviewed restricted bootstrap rather than the default
administrator bootstrap. Registration in the Projects interface does not grant IAM
access, and the deployment role cannot approve its own owner-policy changes.

Configure `revertguard-operator` as the user-controlled source login and
`revertguard-deploy` as the profile assuming the reviewed `RevertGuardDeployment`
role. Renew the source login privately when required. Do not use the account root
identity for application deployment. Account-specific plans and output files stay
outside version control.

## Review and deploy the application

Build and synthesize the exact account-bound infrastructure. Review its concrete
template, resource changes, scoped permissions and parameter values before execution.
The generic commands below contain placeholders; replace them with verified foundation
outputs and the chosen budget email. New accounts require their own setup review.

```sh
npm run cloud:diff -- --profile revertguard-deploy
npm run cloud:deploy -- --profile revertguard-deploy \
  --parameters RevertGuardDev:ApprovedHttpApiId=REVIEWED_API_ID \
  --parameters RevertGuardDev:ApprovedOriginAccessControlId=REVIEWED_OAC_ID \
  --parameters RevertGuardDev:BudgetEmail=operator@example.invalid \
  --parameters RevertGuardDev:RunLimit=10
```

The template diff reads deployed templates without publishing assets or creating a
change set. It does not accept deployment parameter overrides; review exact parameter
values separately. The deployment wrapper verifies the configured role and account,
then invokes CDK. Outputs go to ignored `infra/outputs.json`.

After stack completion, the wrapper configures and verifies the AgentCore-owned log
group with the project's KMS key and 14-day retention. Wait for the native harness
and Gateway targets to report ready. A ready resource is separate from successful
paid-model verification. Guardrail versions are numbered immutable versions; missing
request-screening settings fail closed.

## Configure an operator and demonstrate recovery

Create the intended Cognito operator, add it to the `operators` group, and complete
password setup and authenticator enrollment privately. There is no public cloud
self-registration or built-in shared password.

For an explicitly approved isolated development drill, `npm run cloud:seed -- --profile
revertguard-deploy` publishes a failing fixture and changes only the checkout sandbox's
`dev` alias with a revision precondition. It is a developer tool with real side effects;
the investigator has no seeding permission. Investigate through the signed-in app,
review the exact proposal, approve it once, and verify the required health checks.

Automatic checkout failure signals require an exact configured Cognito owner through
`AutomaticIncidentOwner`. They are disabled by default. A trusted alarm can start an
investigation; it cannot approve or execute a recovery. Connected application setup is
documented in [Connecting projects](CONNECTING-PROJECTS.md).

## Budget and acceptance

The default new-environment allowance is ten lifetime investigations. Screening
attempts also consume an investigation. Changing the limit does not reset usage. The
selected November 27 demo was approved for eleven total and has used all eleven;
further live investigations need a new budget decision. Token observations are partial
usage, not complete AWS billing. Budget notifications are not a hard spending cap.

Live acceptance must distinguish authenticated approval, expiry, revision checks,
single dispatch, provider mutation and health verification. Preserve failed and expired
attempts. Read-only reconciliation may confirm a delayed result; an uncertain mutation
must not be repeated automatically. Record which screening or authorization layer
actually acted. A Guardrails refusal before model invocation is not a model refusal.

The public evidence package contains reviewed observations, not raw logs, account IDs
or approval material. Private assemblies, deployment outputs, runtime state and
credentials are ignored. Commit the dependency lockfiles for reproducible installs.
