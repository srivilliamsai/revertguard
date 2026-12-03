# Operate RevertGuard on AWS

The AWS account owner owns alert delivery, emergency controls, billing and
backups. Workspace operators handle their incidents. The restricted deployment
role publishes a reviewed release to `RevertGuardDev`.

## Respond to alerts

Record the alarm name, UTC timestamp and current release revision. Keep the
record in the private operations log. Use the confirmed recovery SNS topic for
delivery and designate a second account owner as fallback. Verify the fallback
mailbox through the owner process before adding it to SNS.

| Signal | First check | Safe response |
| --- | --- | --- |
| Stale recovery lock | Read the incident, decision, execution claim and latest provider revision. | Keep the lock while dispatch is uncertain. Reconcile read-only. Escalate to the account owner if the provider revision cannot be established. |
| Queue age or dead letter | Compare the oldest message to its incident phase, approval expiry and claim. | Preserve the original message. Redrive only after confirming idempotency and the target state. Use a fresh investigation for stale approvals. |
| Outbox age or dead letter | Check the stream mapping, its iterator and the recorded jobs. | Identify affected incidents before resuming consumption. Follow the recovery guide for a restored stream. |
| Failure signal delayed or dropped | Check the event rule, receiver and exact source ARN against the reviewed project binding. | Correct the binding or event delivery. Record observed failures and obtain a new approval if the deployment has changed. |
| Lock monitor missing | Check the EventBridge schedule, Lambda errors and the expected encrypted log group. | Use an owner read-only lock review until sampling returns. Confirm fresh samples after repair. |
| HTTP API 5xx or p95 latency | Check the API stage, API Lambda errors and recent CloudFormation changes. Compare direct API and CloudFront HTTPS health. | Escalate sustained errors to the release owner. Restore the reviewed known-good release if the evidence ties the failure to a release. |
| CloudFront 5xx | Compare the public health URL, release marker and the API and static origins. | Verify the distribution and origin status. Follow the release recovery guide for a confirmed regression. |
| Missing or failed backup | Check both tables' most recent protected recovery points and backup job status. | Escalate to the backup owner. Verify vault protection and source scope before retrying. |

API and CloudFront alarms monitor errors and latency when traffic exists. Use a
standalone synthetic availability check if the environment requires detection
while idle. Enable it under a reviewed request and cost budget.

The HTTP API can log request ID, route template, status, response latency and
integration latency to the encrypted `RevertGuardDev-ApiAccess` log group for
14 days. `ApiAccessLogging` defaults to `disabled`. Enable it only after the
owner reviews the permissions for the exact API and log delivery. Some HTTP API
log delivery actions are account-wide in IAM. Keep that authority in the owner
path. After enabling, make a health request and verify the actual log fields
and retention. [HTTP API access logging](https://docs.aws.amazon.com/apigateway/latest/developerguide/http-api-logging.html)

## Pause new recovery work

Use the owner session in **DynamoDB → Explore table items** for the `State` table
listed in the `RevertGuardDev` CloudFormation outputs. Record your reason, current
revision and UTC time. On the item whose string key `pk` is `CONTROL#RECOVERY`,
set `paused` to Boolean `true`. Create that one item if necessary. The application
runtime roles can read this control record. The change takes effect at the next
admission, approval or dispatch check. Previously accepted AWS provider requests
can finish. Inspect their recorded phases and resulting deployment revisions.

Verify that existing incident history still opens and awaiting approvals indicate
the pause. Check in-flight work and its locks before setting `paused` to Boolean
`false`. Start fresh investigations for work closed during the pause. Repeated
delivery uses the recorded incident, decision and execution claim.

## Viewer TLS and sign-in

Use an owner-approved `WebsiteHostname` and a matching issued `ViewerCertificateArn`
in ACM in `us-east-1`. The paired parameters configure CloudFront with SNI and
`TLSv1.2_2025`. The existing distribution and Cognito client are reused. Review
the DNS record, certificate coverage and Cognito callback and logout URLs in
the exact change set. Verify HTTPS health, sign-in and protected deep links on
the approved hostname. Verify that TLS 1.2 and 1.3 connect and older versions are
rejected before using the hostname for broader traffic. The default CloudFront
certificate uses the service's standard TLS policy while the parameters are empty.
[CloudFront certificate requirements](https://docs.aws.amazon.com/AmazonCloudFront/latest/DeveloperGuide/cnames-and-https-requirements.html)

## Cost and resource usage

Verify the `RevertGuardBuild` monthly budget and inbox. The existing $40
account-wide budget sends actual-cost alerts at 50%, 75% and 90%. Use AWS Budgets
to add a 100% forecast notification to this existing budget, with the same
owner-approved recipient. Preserve the budget limit and actual notifications.
Add the notification through AWS Budgets because CloudFormation replaces the
budget when its notification list changes. The app enforces the investigation
allowance through the State transaction. [AWS Budgets notification API](https://docs.aws.amazon.com/aws-cost-management/latest/APIReference/API_budgets_CreateNotification.html)

Once the billing owner activates the existing `project` and `environment` cost
allocation tags, export a dated monthly baseline for `project=revertguard` and
`environment=hackathon-dev`. Group by service and usage type for Bedrock,
AgentCore, Lambda, API Gateway, CloudWatch, DynamoDB, Backup, S3 and CloudFront.
Record unallocated charges and credits separately with the export's cost basis.
Use the preceding full month and month-to-date to review forecast alerts. Store
the billing export privately. [AWS cost allocation tags](https://docs.aws.amazon.com/awsaccountbilling/latest/aboutv2/custom-tags.html)

Record investigate attempts, completed investigations, reported token usage and
coverage, dashboard response p95 and DynamoDB consumed read capacity over the
same period. Review read amplification using dashboard requests and RCU totals.
The investigator logs one `investigation_usage` observation per completed worker
run. Its read totals cover DynamoDB read calls made inside that worker. Record
tool calls, transaction consumption, and any missing capacity or token reports
separately when analyzing the complete workload.
Compare like workloads before proposing a higher allowance. Token and DynamoDB
observations describe use. Reconcile them to itemized billing for cost decisions.

## Data handling and retention

| Data | Classification and access | Retention |
| --- | --- | --- |
| Cognito accounts, signup reservations and subject mappings | Restricted. Owner console and exact registration roles. Keep credentials and tokens out of logs, reports and support messages. | Keep the quota ledger and required audit references. Remove or anonymize identity data only through the owner process after checking recovery ownership and deletion requirements. |
| Incidents, decisions, execution claims, locks and project bindings | Restricted. Owners read their own workspace data. Runtime roles write only their workflow record families. | Retain audit history and safeguard state through recoverable backups. Resolve active leases and provider uncertainty before any approved retention migration. |
| Deployment evidence and Bedrock inputs | Restricted. Send bounded redacted evidence through the configured request or evidence screening path. Store approved outputs through the workflow service. | Keep the redacted audit evidence with the incident. Keep raw provider evidence in its configured AWS log group. |
| AWS access logs and application logs | Internal operational data. Restrict reads to the owning team and deployment diagnostic roles. Exclude request bodies, credentials and query strings from API access logging. | Set RevertGuard log groups to 14 days. Confirm connector log retention with each project owner. |
| Recovery points and private release records | Restricted. Independent backup custodian or approved release owner. Keep signed packages and change-set evidence outside version control. | Use the reviewed vault and release retention windows. Retain the selected restore point while it is supported. |
| Public evidence | Public after review. Publish only checked, redacted examples and aggregate results. | Keep its date, provenance and simulation or live label with the evidence. Review additions before publishing. |

[Backup and disaster recovery](RECOVERY.md) · [Verified releases](RELEASE.md) · [Project connector requirements](CONNECTING-PROJECTS.md)
