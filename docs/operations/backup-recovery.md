# Backup and recovery guide

Use the [detailed recovery procedure](../RECOVERY.md) and the [owner-managed backup template](../../infra/recovery-backup.template.json).

1. In the approved Region, identify the exact **State** and **SignupLedger** tables. Verify encryption, deletion protection, and point-in-time recovery.
2. In the owner console, review AWS Backup service opt-in and advanced DynamoDB backup settings. Approve retention, backup storage charges, recovery ownership, and any secondary destination.
3. Review the separate backup stack with its schedule off. Verify the protected vault type, retention, and the backup source role before approving an active schedule or on-demand job.
4. Inspect completed points for both exact tables. An independent copy also needs a completed job and point in the approved destination.
5. Rehearse restoration into new isolated tables. Reconcile identities, approval state, queued jobs, and locks before considering cutover. Measure recovery time and recoverable data age from the drill.

A restore creates separate tables for inspection. Keep the application's active data and triggers outside the drill. RevertGuard application version restoration follows the [verified release procedure](../RELEASE.md#restore-an-application-release).

[Disaster recovery design](../architecture/disaster-recovery.md) · [Owner drill checklist](../RECOVERY.md#timed-restore-drill)
