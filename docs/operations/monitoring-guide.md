# Monitoring guide

Use Dashboard to see each service's recorded status and last check. Choose **Check health** when you need an explicit observation. The AWS owner reviews CloudWatch and SNS configuration for the deployment.

| Signal                                | First response                                                                                                  |
| ------------------------------------- | --------------------------------------------------------------------------------------------------------------- |
| Application alarm or pipeline failure | Check the exact registered source, current running version, and related incident                                |
| Queue age or dead letter              | Inspect the affected job, decision, claim, expiry, and current provider state before redrive                    |
| Stale lock or missing samples         | Read the owning incident and provider revision. Use the owner reconciliation procedure if dispatch is uncertain |
| HTTP API latency or 5xx               | Compare the public health response with the API stage, Lambda errors, and recent release changes                |
| Public CloudFront 5xx                 | Check the distribution and origins, then verify the approved revision                                           |
| Backup missing or failed              | Check both protected recovery points and job status with the backup owner                                       |

Confirm the operator's SNS subscription and inspect a delivery under the approved notification procedure. Contact the application owner for sustained failures. Record time, alarm, release, incident, and outcome in the private operations log.

An owner can review access logging permissions and enable the existing API log format for the approved stage. The runbook also covers the recovery pause and cost reporting.

[Operations runbook](../OPERATIONS.md) · [Monitoring architecture](../architecture/monitoring-architecture.md)
