# RevertGuard application deployment review

> Public source note: historical account identifiers, operator identity and personal paths below use placeholders. Original private verification records remain in ignored build artifacts.

> This is the original deployment review. The assembly and manual helper below are
> superseded by [the current deployment recovery review](AWS-DEPLOYMENT-RECOVERY.md).
> The current assembly is `.cloud-build/application-recovery/native-logs-cdk.out`;
> the current deployment command also verifies native runtime logging after CDK.

**23 November update:** the user authorized the agent to carry out application
deployment. The reviewed attempt uploaded assets but failed during resource creation.
The application is unavailable. See [Deployment recovery](AWS-DEPLOYMENT-RECOVERY.md)
for actual failures, retained resources and the prepared correction. Approved cleanup
of the failed record is complete. Reuse of its key and empty pool is being prepared;
the validated cloudfront-v4 owner policy correction is manually applied and verified.
The original command and assembly below describe the historical first attempt and
must not be rerun. The current reviewed assembly is in application-recovery/cdk.out.

Prepared on 22 November 2026 for **123456789012 / us-east-1**. The owner manually
completed `RevertGuardIdentity`, `RevertGuardFoundation` and `RevertGuardToolkit`.
Read-only checks verified their setup. **The application has not been deployed.**
The next manual operation creates **RevertGuardDev** using the bounded
`revertguard-deploy` profile and the prepared CDK assembly.

## Concrete changes

The successful template-only diff contains **81 resource additions**, no removals
and no modifications to existing stack resources. The application adds routes and
integrations to the existing foundation API and uses its S3 origin access control.
It does not recreate those resources or change the setup policies/roles.

| Component | Prepared behavior |
| --- | --- |
| Website | CloudFront, private S3, application assets and deployment configuration |
| Sign-in | Cognito operator pool, public PKCE client, required TOTP MFA, no self-registration |
| API and workers | Eight Lambda functions, including asset deployment and the isolated checkout sandbox; separate investigation and execution workers |
| State and delivery | One DynamoDB table, five queues including dead-letter queues, three event source mappings |
| Agent | Native managed harness, Nova 2 Lite US profile, three read tools, Gateway policies and fail-closed hooks |
| Content screening | One Guardrail and a pinned numbered version |
| Permissions | Ten roles, each under `/revertguard/runtime/` with `RevertGuardRuntimeBoundary`; only the recovery executor gets sandbox alias updates |
| Encryption and logs | One project KMS key and eight log groups |
| Budget | Account-wide $40 monthly budget; email alerts at $20, $30 and $36 |

The initial allowance is **ten total investigations**, not ten per month. Budget
alerts are notifications, not a spending cap. Deployment creates billable resources;
paid model invocation and actual runtime acceptance remain subsequent steps. The
budget uses the approved email below. The application operator invitation is a later
manual step, after deployment.

The state table, operator pool, buckets, log groups and KMS key are retained. Stack
deletion alone will not remove their data or eliminate their storage/key charges.

## Parameters and reviewed files

| Parameter | Value |
| --- | --- |
| `ApprovedHttpApiId` | `ud1z3clctb` |
| `ApprovedOriginAccessControlId` | `E37ZKRLU6PY31N` |
| `BudgetEmail` | `operator@example.invalid` |
| `RunLimit` | `10` |
| Bootstrap version | SSM `/cdk-bootstrap/revertgrd/version`, verified value `34` |

The prepared files are under `.cloud-build/application-review/`:

- `cdk.out/RevertGuardDev.template.json`: exact account-specific application template.
- `cdk.out/RevertGuardDev.assets.json` and staged `asset.*` files: local application assets.
- `diff.txt`: successful comparison with AWS using the restricted profile.
- `parameters.json`: four explicit deployment values.
- `preflight.json`: successful identity, model-availability and bootstrap metadata checks.
- `review.json`: resource inventory, template/asset hashes and verification limits.
- `deploy-manually.sh`: prepared command for the owner; it has not been executed.

Template SHA-256:
`ac28f3d7d7223135bc5955183649900dd95608a5a80e8edd1cce210e21b4f44a`.
The asset manifest hash is
`8b979a682ac76fef667c88af8d96239fe1030dab113b84196e1347c1cd72f5bd`.

Fresh local ARM64 packaging, production frontend build, all 15 infrastructure checks
and strict synthesis pass. All 21 packaged Python source files match their sources.
These were the pre-deployment results. The subsequent attempt uploaded the assets
but failed during creation; no model has been invoked.

The diff uses [CDK's template method](https://docs.aws.amazon.com/cdk/v2/guide/ref-cli-cmd-diff.html),
which compares templates without creating a change set. Its successful result does
not prove that every service will accept deployment or that runtime permissions work.
It does not accept deployment parameters; their reviewed values are listed above.

## Manual deployment

Use **Terminal** for the application so CDK can publish the staged assets. The three
setup stacks used console uploads; uploading the application JSON alone would leave
its Lambda and website assets unpublished.

After reviewing the files, run:

```sh
zsh /path/to/revertguard/.cloud-build/application-review/deploy-manually.sh
```

The script reruns metadata preflight, then runs this command from the project folder:

```sh
npm run cloud:deploy -- \
  --app .cloud-build/application-review/cdk.out \
  --profile revertguard-deploy \
  --parameters ApprovedHttpApiId=ud1z3clctb \
  --parameters ApprovedOriginAccessControlId=E37ZKRLU6PY31N \
  --parameters BudgetEmail=operator@example.invalid \
  --parameters RunLimit=10 \
  --require-approval any-change \
  --telemetry=false --notices=false
```

CDK shows the permission changes and asks for confirmation in Terminal before applying
them. This uses the prepared assembly rather than synthesizing a different template.
If browser login has expired, renew `revertguard-operator` privately and rerun; do not
switch to the owner/root profile. A permission failure needs a specific reviewed
adjustment, not an administrator fallback.

After success, the console should show a fourth stack, `RevertGuardDev`, with
CREATE_COMPLETE. Outputs are written to `infra/outputs.json`. The next steps are
read-only resource verification and the manual Cognito operator setup. A successful
stack alone is not proof of a working agent, Guardrails or real checkout recovery.
