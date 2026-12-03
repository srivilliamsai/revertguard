# Use cases

## Connect a deployment

An operator registers a development or staging project with exact deployment resources, a log group, and health checks. The operator saves an immutable release, then hands the setup plan to the AWS owner. Once the owner deploys a reviewed binding, the operator verifies the healthy release and opens the project workspace.

## Investigate degraded service health

A configured failure signal or operator report queues an investigation. The worker reads the running release, recent errors, and the approved recovery procedure. It can record a no-action result for a healthy running release, request review when the evidence is incomplete, or offer a proposal for a supported regression.

## Approve and verify recovery

The operator reviews the exact deployment revision and healthy release, then chooses **Approve rollback** before expiry. The executor verifies the decision, claims it once, applies the bound change, and checks the restored service. If the initial probes are inconclusive, the operator reads the result and follows the reconciliation procedure.

## Read evidence and history

A signed-in operator can inspect their incidents, see recorded health, run an explicit health check, and export selected metrics. Visitors can open the [public Evidence page](https://d2djp5uky1a2hf.cloudfront.net/proof) to review redacted demonstrations.

[User manual](../USER-MANUAL.md) · [Connection requirements](../CONNECTING-PROJECTS.md)
