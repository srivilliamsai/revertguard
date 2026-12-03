# Disaster recovery architecture

DynamoDB point-in-time recovery covers State and the signup ledger in the design. The independent-backup template provides a retained logically air-gapped vault and a two-table selection. Its schedule starts disabled. The owner verifies regional settings, retention, scope, and cost before enabling a schedule or approving a secondary copy.

```mermaid
flowchart TD
  accTitle: RevertGuard backup and isolated restore paths
  accDescr: State and the signup ledger have PITR. An independent owner-approved archive provides recovery points for a restore into isolated tables, followed by reconciliation and acceptance.
  State["State and signup ledger"] --> PITR["DynamoDB point-in-time recovery"]
  State --> Vault["Owner-approved AWS Backup vault"]
  Vault --> Copy["Optional approved secondary copy"]
  PITR --> Restore["Restore into isolated tables"]
  Vault --> Restore
  Copy --> Restore
  Restore --> Fence["Keep old streams, jobs, and triggers fenced"]
  Fence --> Identity["Reconcile Cognito identities and authorization"]
  Identity --> Verify["Validate application and record recovery measurements"]
```

The restore drill uses new names and keeps the deployed stack outside the rehearsal. Account identifiers and provider receipts stay in private evidence. Measure application recovery time after the last acceptance check, and record data age for both tables from their latest verified checkpoints.

A successful table restore establishes data recovery for that table. A workload-level drill also validates ownership, authentication, streams, the exact application release, and intended service configuration.

[Backup and recovery guide](../operations/backup-recovery.md) · [Detailed restore procedure](../RECOVERY.md)
