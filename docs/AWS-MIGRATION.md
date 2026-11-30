# AWS setup and deployment

RevertGuard runs as a deterministic local simulator by default. Cloud mode is a
separate implementation using Cognito, API Gateway, Lambda, DynamoDB, SQS, Bedrock
Guardrails and the native AgentCore managed harness. The infrastructure targets
`us-east-1`. Local and SDK-mocked tests do
not establish live AWS authorization or model behavior.

Each application needs an explicitly reviewed connection, healthy release and
application-specific validation. See [Connecting projects](CONNECTING-PROJECTS.md).

## Prepare the application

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

Choose the deployment account and its approved development resources. Authenticate
through a configured AWS profile. Keep passwords, MFA, cookies and tokens private;
credentials do not belong in the repository or application forms.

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
outputs, the chosen budget email and investigation limit. New accounts require their
own setup review. Preserve reviewed parameter values when updating an existing stack.

```sh
npm run cloud:diff -- --profile revertguard-deploy
npm run cloud:deploy -- --profile revertguard-deploy \
  --parameters RevertGuardDev:ApprovedHttpApiId=REVIEWED_API_ID \
  --parameters RevertGuardDev:ApprovedOriginAccessControlId=REVIEWED_OAC_ID \
  --parameters RevertGuardDev:BudgetEmail=operator@example.invalid \
  --parameters RevertGuardDev:RunLimit=REVIEWED_INVESTIGATION_LIMIT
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

The owner grants access through the Cognito `operators` group. Operators complete
password setup and authenticator enrollment privately. During the five-account
rollout, use the registration and approval procedure below.

For an explicitly approved isolated development drill, `npm run cloud:seed -- --profile
revertguard-deploy` publishes a failing fixture and changes only the checkout sandbox's
`dev` alias with a revision precondition. It is a developer tool with real side effects;
the investigator has no seeding permission. Investigate through the signed-in app,
review the exact proposal, approve it once, and verify the required health checks.

Automatic checkout failure signals require an exact configured Cognito owner through
`AutomaticIncidentOwner`. They are disabled by default. A trusted alarm can start an
investigation; it cannot approve or execute a recovery. Connected application setup is
documented in [Connecting projects](CONNECTING-PROJECTS.md).

## Open or close operator registration

1. Install the registration trigger's runtime boundary permission for `cognito-idp:AdminGetUser` on the project-tagged user pool. The trigger's own role restricts that read to the exact pool. Review the IAM changes in the owner-controlled Identity stack.
2. Deploy the reviewed application change set with `PublicRegistration=closed`. Preserve the existing pool, domain, client, callback and operators group. Verify the branded sign-in, password-reset entry point, authenticator challenge and return to an existing protected incident using an existing operator.
3. Test the five-place limit in a separate test pool. Keep the live seats available for users. Change only the application stack parameter to `PublicRegistration=open` once sign-in and quota verification pass. To close public signup again, set the parameter back to `closed`.
4. When a user requests access, open **Cognito → User pools → the RevertGuard pool → Users**, select the exact user, and check that the email is verified. Use **Add user to group** and choose **operators** only if that person should be able to investigate and approve live sandbox changes. Ask them to choose **Sign in again**. Removing the group affects newly issued access tokens. Existing tokens expire after 15 minutes.

### Reservations and abandoned signup

The retained SignupLedger table counts holds and completed registrations together. The key is `SIGNUPS#<pool ID>`. Its `used` counter is updated atomically with a place keyed by the SHA-256 of the exact UTF-8 email received by Cognito. Confirming the email binds the place to the Cognito subject. Admin-created invitations also reserve a place. Deleting a completed account or resetting a password does not release it.

For an abandoned hold, close new registrations and coordinate with other administrators. Verify that the original user never completed confirmation and can no longer confirm. For an unconfirmed account, disable it, verify its state and remove it through the owner process. Recheck the directory, audit history and the ledger with a strongly consistent read. If confirmation or deletion history is uncertain, keep the hold. Only a proven abandoned `pending` hold may be released. In a single DynamoDB UpdateItem on the pool row, use `REMOVE #seat ADD #used :minusOne` conditioned on `#seat = :pending AND #used >= :one`. Map `#seat` to the exact email digest and `#used` to `used`. The numeric values are -1 and 1, and `:pending` is the string `pending`. Record the owner action and reopen registration when ready. Never reset the row or decrement the counter separately.

## Budget and recovery verification

The default new-environment allowance is ten lifetime investigations. Screening
attempts also consume an investigation. Changing the limit does not reset usage.
Review the configured limit and used counter before starting a live investigation.
Token observations are partial usage, not complete AWS billing. Budget notifications
are not a hard spending cap.

Live acceptance must distinguish authenticated approval, expiry, revision checks,
single dispatch, provider mutation and health verification. Preserve failed and expired
attempts. Read-only reconciliation may confirm a delayed result; an uncertain mutation
must not be repeated automatically. Record which screening or authorization layer
actually acted. A Guardrails refusal before model invocation is not a model refusal.

The public evidence package contains reviewed observations, not raw logs, account IDs
or approval material. Private assemblies, deployment outputs, runtime state and
credentials are ignored. Commit the dependency lockfiles for reproducible installs.

## Workflow alerts and State recovery

1. Deploy the application with `RecoveryAlertDelivery=disabled` to install the alarms
   and authorize CloudWatch to encrypt messages for the exact recovery topic.
2. In the account owner's CloudFormation console in `us-east-1`, create
   `RevertGuardNotifications` using the [notification template](../infra/recovery-notifications.template.json).
   Enter the existing `RevertGuardDev` encryption key ARN and the `BudgetEmail` address.
   Review the encrypted topic, the topic policy for this account's recovery alarms,
   and one email subscription. Confirm the SNS subscription in that mailbox.
3. Update `RevertGuardDev` with `RecoveryAlertDelivery=enabled`. Verify the alarm's
   SNS action and email delivery using an explicitly labelled recovery-alert test.

The alarms cover investigation and execution queue age, DynamoDB outbox lag, visible
dead letters, and delayed or dropped Lambda failure signals. The scheduled observer
samples recovery locks every minute. An expired lease, a legacy lock without a lease
timestamp, or missing observer samples can raise an alarm. Check the recorded decision,
lease, dispatch receipt and actual deployment revision before redriving any message.
Expired pre-dispatch executions can close atomically on a read, delivery or later
approval. Keep uncertain writes locked until read-only evidence resolves the outcome.

The workflow `State` table uses DynamoDB point-in-time recovery with the default
35-day window. Rehearse a restore to a new, isolated table and record the selected
restore time and elapsed recovery time. Check the encryption, `ByOwner` index,
incidents, decisions, locks, release records and outbox jobs while consumers remain
detached. Compare restored approvals and receipts with provider revisions and audit
history. Reconcile stale and uncertain work before enabling any restored stream mapping
or queue consumer. Reapply stream, deletion protection and backup settings during a
reviewed cutover. [DynamoDB restore behavior](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/pointintimerecovery_restores.html)
