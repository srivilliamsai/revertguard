# Backup and disaster recovery

RevertGuardDev configures DynamoDB point-in-time recovery (PITR) for both `State`
and `SignupLedger`. PITR restores a table to a new name. The owner-managed
[backup template](../infra/recovery-backup.template.json) adds scheduled recovery
points in a retained, compliance-locked AWS Backup logically air-gapped vault
with an AWS-owned encryption key. AWS Backup uses a dedicated owner-managed
role scoped to these two development tables. [DynamoDB PITR](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/pointintimerecovery_restores.html)
· [Logically air-gapped vaults](https://docs.aws.amazon.com/aws-backup/latest/devguide/logicallyairgappedvault.html)

The independent archive is established when AWS shows completed recovery points
for both tables in the protected vault. A disaster recovery drill is complete
when an isolated environment has restored and reconciled the data, verified its
control plane and recorded elapsed recovery time and recoverable data age.

## Owner preflight

1. In **CloudFormation → RevertGuardDev → Resources**, identify the physical
   DynamoDB tables for the `State` and `SignupLedger` logical resources. Verify
   the account and Region before continuing. In DynamoDB, confirm both tables
   are active with deletion protection and PITR on. Record the key ID from the
   State table's encryption details. Use identifiers only in the private
   deployment record.
2. In **AWS Backup → Settings**, verify DynamoDB is opted in and advanced
   DynamoDB backup is enabled in the same Region. The read-only CLI check
   below should return `true` for both entries. If either is false, the
   owner reviews the regional setting and its effect on other plans before
   enabling it. [Advanced DynamoDB backup](https://docs.aws.amazon.com/aws-backup/latest/devguide/advanced-ddb-backup.html)
3. Check existing selections for these tables. The proposed daily schedule,
   14-day retention, optional copy and restore rehearsal have separate storage,
   transfer and restored table costs. Estimate them from the two table sizes,
   change rate, destination Region and drill lifetime before approving
   protection. Confirm who receives failed-job and stale-backup notifications.
   [AWS Backup pricing](https://aws.amazon.com/backup/pricing/)
4. Decide which independently administered account can receive a vault share.
   Restrict access to named recovery custodians and document the restore role and
   destination encryption key there. For a Region outage, use an approved
   destination vault in a second Region and verify a completed copy to it.
   Cross-account copies require AWS Organizations configuration and a destination
   vault policy that permits the specific source role to copy into it. A shared
   vault and a copied recovery point each need their own restore verification.
   [AWS Backup cross-account copies](https://docs.aws.amazon.com/aws-backup/latest/devguide/create-cross-account-backup.html)

```sh
aws backup describe-region-settings --region us-east-1 --no-cli-pager \
  --query '{DynamoDB:ResourceTypeOptInPreference.DynamoDB,AdvancedDynamoDB:ResourceTypeManagementPreference.DynamoDB}'
```

Run AWS commands in the intended signed-in owner environment. Check
`aws sts get-caller-identity` before switching accounts or Regions.

## Enable independent protection

1. Review a **create** change set for the separate `RevertGuardOwnerBackup`
   stack in the same account and Region as RevertGuardDev. Use the backup
   template. Supply the two physical table names and `StateKeyId`. Acknowledge
   vault creation and retention with `create-and-retain`, set `Schedule` to
   `off`, and leave `IndependentCopyVaultArn` blank. The owner approves creation
   of two retained vaults and one AWS Backup source role. Check that the
   change set has zero modifications or replacements in RevertGuardDev.
2. Verify the protected vault is available, has the logically air-gapped type,
   and uses compliance-mode retention. Review the source role's trust and
   exact resource permissions. Confirm the source State key policy permits
   the scoped AWS Backup use under the account's IAM controls. The protected
   recovery points use the vault's independent key.
3. In a second reviewed change set, set `Schedule` to `daily`. It runs at
   05:00 UTC with a one-hour start window and a four-hour completion window.
   The compatibility vault is required by AWS Backup. Advanced DynamoDB jobs
   should put recovery points directly in the protected vault. A recovery
   point in the compatibility vault is a failed coverage check. Check the job
   details and opt-in settings before investigating any retries.
   [Primary backups to a logically air-gapped vault](https://docs.aws.amazon.com/aws-backup/latest/devguide/lag-vault-primary-backup.html)
4. To verify protection, inspect **AWS Backup → Jobs** and both vaults. Record
   a completed backup job and recovery point in the protected vault for each
   exact table ARN. Check that the points are encrypted and report the planned
   retention. Verify the next scheduled run and review notification delivery
   for failures and backups older than the approved threshold. For independent
   copies, require a separate completed copy job and destination recovery point
   for each table. Inspect results after any schedule, permissions or destination
   change. [Monitoring AWS Backup](https://docs.aws.amazon.com/aws-backup/latest/devguide/monitoring.html)

### Optional independent copy

Create and administer the destination under the approved recovery owner.
Review its encryption, retention bounds, exact
`backup:CopyIntoBackupVault` principal and destination key access. Set
`IndependentCopyVaultArn` only after approving the additional cost. The template
restricts its source role to this destination and its tagged backup points.
For an independent account restore from the protected vault, the owner can use
AWS RAM to share the vault with the approved recovery account. Review which
points the recipient can see before sharing. [AWS Backup vault sharing](https://docs.aws.amazon.com/aws-backup/latest/devguide/logicallyairgappedvault.html)

### Pausing or recovering a partial rollout

Let active jobs finish before changing `Schedule` to `off`. This removes the
plan and table selection while retaining
both vaults and existing points through their lifecycles. If vault creation
partially fails, inspect stack events and both vault names before retrying.
CloudFormation retention may leave an existing vault after rollback. Review
its protection and ownership before importing or reusing it. Preserve all
completed recovery points and the source tables during troubleshooting.

## Timed restore drill

Agree the target account, Region, data handling, cleanup and expected AWS
charges before starting. Use a separate recovery account or a dedicated isolated
environment with credentials scoped to two new table names. Use a restore role
and encryption key controlled by the recovery owner. Record the declared incident
time in UTC before the first recovery action. Keep the deployed application's
tables, identity stack, rollback target and notifications outside the exercise.

1. **Select recovery points.** Record the source table, recovery point
   timestamp, vault and backup or copy status for each table. For the regional
   outage scenario, select both points from the secondary Region. To exercise
   separate account recovery, use the shared vault or independent copies from
   the approved account. A PITR drill measures the source account recovery
   route.
2. **Restore to isolated names.** In the appropriate AWS Backup vault, choose
   **Restore** for each recovery point and supply distinct new table names,
   such as `rg-dr-<drill-id>-state` and `rg-dr-<drill-id>-signup`. Use the
   recovery account key and exact scoped restore role. For CLI automation, use
   an idempotency token unique to each drill and table and persist both job IDs.
   Wait for both jobs to complete and both tables and their indexes to be active.
   [AWS Backup DynamoDB restore fields](https://docs.aws.amazon.com/aws-backup/latest/devguide/restoring-dynamodb.html)
3. **Reconcile state in isolation.** Compare sanitized counts and known
   checkpoints for incidents, decisions, projects, deployment records, outbox
   jobs and locks. Check the key schema, `ByOwner` index and encryption. Reapply
   required table protection, TTL, tags, alarms and PITR before any approved
   cutover. Keep event rules, stream mappings, queue consumers, write
   credentials and registration triggers detached while inspecting the tables.
   Compare uncertain dispatches with read-only provider evidence and audit
   records. Expired approvals and historical outbox jobs require explicit
   reconciliation and a fresh authorized decision before any new dispatch.
4. **Reconcile registration and ownership.** Compare the recovery ledger's
   completed and reserved seats with verified Cognito accounts. Keep signup
   closed while fixing discrepancies. Review groups and identity IDs before
   restoring workspace access. The table backups do not contain the Cognito
   user pool. If replacing the pool, establish and verify each user ID mapping
   and re-enroll approved users with MFA before exposing restored records.
5. **Verify isolated service readiness.** Use the known CI-tested release and
   approved infrastructure description. Validate authentication, read-only
   views, owner isolation, a synthetic incident, approval expiry, revision
   checks, single-use execution against an isolated target, and alert delivery.
   Keep real connector mutation and previously queued work disabled. Record
   the time when the last required validation succeeds. A full failover also
   requires a reviewed deployment binding the restored tables and recovered
   identity to the application. The default application stack creates its own
   tables and a new user pool for a new environment.
6. **Record results and clean up.** Record each approval, job ID, evidence
   location, check and exception. Keep sensitive identifiers and data out of
   public artifacts. Any cleanup requires separate approval and a verified
   list of the temporary resources created for this drill.

### Measurement and evidence

Proposed development objectives are four hours to restore the isolated
application and at most 30 hours of recoverable data loss when using daily
protected backups. Confirm these objectives with the owner before the drill.
An additional regional recovery objective requires a verified secondary copy.

| Measure | How to record it |
| --- | --- |
| Backup coverage | Both exact table resources have a completed recovery point in the protected vault within the approved freshness threshold. For a Region outage claim, both copies are also completed in the second Region. |
| Restore time | Record the declaration time, restore start and completion, and reconciliation end separately in UTC. |
| Recovery time objective (RTO) | Measure from the declared incident time to the last passing control-plane acceptance check. Report table restore time separately if the application did not reach readiness. |
| Recovery point objective (RPO) | Measure from the declared incident time to the latest pre-incident checkpoint independently verified for both tables. Record each table's backup age and any uncertainty. A pair of DynamoDB backups does not provide a joint transactional snapshot. |
| Release match | Keep the CI run and artifact digest, infrastructure and config revision, and evidence that the recovery environment uses them. |
| Outcome | Compare the measured RTO and RPO with owner-approved targets. Record `unverified` if a required check or measurement is missing. |

The protected archive and the full failover drill require their own live
evidence. Template validation alone establishes the intended configuration.
