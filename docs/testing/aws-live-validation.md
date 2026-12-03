# AWS live validation

Run a live acceptance check against an approved development binding and the exact CI-tested release. Read actual stack and deployment state before making a recovery decision.

## Acceptance checks

1. Verify the live CloudFormation template, Lambda package hashes, public frontend files, Cognito client, and API and frontend release markers with the [release verifier](../RELEASE.md#verify-a-release).
2. Open the public Evidence page and sign in privately with an approved operator. Confirm Dashboard loads and a protected incident link returns to its exact record. Check that signed-out access to private API routes is denied.
3. Read the bound target and confirm its environment, provider revision, saved healthy release, and guard requirements. Check that the investigation allowance and the operator are available before an approved drill.
4. When a drill is authorized, verify that the configured failure can create an incident automatically, the harness records evidence, and the proposal names the exact target, version and deadline. An authenticated operator reviews and approves the intended change.
5. Read back the decision and single-use claim, the restored revision, and each health check. Record any propagation delay or read-only reconciliation. Verify the final lock state and alarm status for the exercised path.
6. For independent backups and disaster recovery, capture recovery points and isolated restore measurements as separate acceptance checks.

## Published evidence

The [Evidence page](https://d2djp5uky1a2hf.cloudfront.net/proof) and [manifest](../../public/evidence/manifest.json) document a recorded AWS checkout Lambda recovery from v9 to v8 on November 26, 2026, with checkout, pricing, and contract checks. The manifest also identifies five separate AWS request-screening outcomes and the local simulator results. Use the dates and scope when citing these observations.

Validate ECS, CodeDeploy, and CloudFront recovery against their own approved AWS targets before relying on them. Keep account identifiers, authentication artifacts, and raw operational evidence in the private acceptance record.

[Monitoring guide](../operations/monitoring-guide.md) · [Backup and recovery](../operations/backup-recovery.md)
