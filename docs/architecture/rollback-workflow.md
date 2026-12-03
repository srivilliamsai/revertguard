# Rollback workflow

The executor starts from a recorded approval for the proposed healthy release. It rechecks the owner, target, project configuration, expiry, provider revision, and expected current version. It records dispatch before making the provider request.

| Provider               | Scoped operation and precondition                                                                               |
| ---------------------- | --------------------------------------------------------------------------------------------------------------- |
| Lambda                 | Update the registered alias to the saved numeric version with the provider revision precondition                |
| ECS                    | Select the saved rolling task definition with pinned images under the shared deployment guard                   |
| EC2 through CodeDeploy | Deploy the pinned versioned S3 bundle to the configured in-place group under the shared guard                   |
| CloudFront and S3      | Change the registered origin path using the distribution ETag, then invalidate the configured viewer path scope |

The executor checks the restored version and runs the configured health, business, and contract probes. The built-in checkout deployment checks checkout totals, pricing, and the response contract. The observed provider revision must remain stable during verification.

Provider propagation or a lost response can produce **Needs review**. The incident retains execution evidence for read-only reconciliation. Reconciliation tests the recorded expected deployment and does not dispatch another write. A website with unresolved cache invalidation needs operator inspection before it can be marked verified.

[Supported platforms and artifacts](../CONNECTING-PROJECTS.md#supported-deployment-units) · [Approval workflow](approval-workflow.md) · [Runbook](../operations/troubleshooting.md)
