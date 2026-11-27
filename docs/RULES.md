# Recovery rules and enforcement

The investigator recommends a bounded recovery. The authenticated controller and
executor independently decide whether the proposed change is authorized.

| Rule                                                     | Enforcement                                                                                                                                                      |
| -------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Change only approved development or staging deployments. | Exact target, account, region and resource bindings; reviewed connection manifests; scoped IAM and Gateway policies. Project registration grants no permissions. |
| Keep investigation separate from execution.              | Three fixed read-only tools for deployment state, recent errors and the approved runbook. The managed harness has no approval or deployment-write tool.          |
| Require an authenticated operator's approval.            | Cognito identity, owner-scoped records and a separate decision endpoint. Descriptions, logs and model output cannot grant approval.                              |
| Bind approval to one exact proposal.                     | An immutable action hash binds the operator, target, versions, revision, evidence, runbook and expiry.                                                           |
| Expire approvals and consume them once.                  | Server-time checks at decision and execution; conditional transactions, immutable decisions and idempotency keys. Storage TTL does not authorize an action.      |
| Reject proposals after deployment state changes.         | Fresh authoritative reads, provider preconditions and revision comparison. ECS and CodeDeploy require the shared deployment guard.                               |
| Treat external text as untrusted evidence.               | Request, evidence and response screening; strict recommendation schemas; fixed tools; fail-closed hooks and independent authorization checks.                    |
| Stop automatic changes after an uncertain execution.     | Durable locks, single dispatch, retained execution records and authenticated read-only reconciliation.                                                           |
| Render dashboards from stored observations.              | Owner-scoped queries, bounded pagination and allowlisted exports. Explicit health checks use a server-side cooldown.                                             |
| Keep public evidence separate from private operations.   | Static, redacted records; no private API requests or recovery controls on the public Evidence page.                                                              |

## Recovery preconditions

The controller checks the target and project configuration, approved healthy release,
current deployment state, ownership, proposal expiry and expected revision. The
executor repeats the relevant checks before dispatching the provider operation.
A healthy service or an external dependency failure is not a rollback candidate.

Lambda uses an alias revision precondition. CloudFront uses the distribution ETag.
ECS and CodeDeploy require coordinated deployment writers using the project guard.
See [Connecting projects](CONNECTING-PROJECTS.md) for provider-specific requirements.

## Verification and evidence

Required health, business and response-contract checks determine whether recovery is
verified. Unknown or delayed results remain under review; they do not authorize a
second deployment write.

Evidence must identify its scope. Simulator fixtures, SDK-mocked checks, request
screening and recorded AWS recovery are separate observations. Blocking a request
before native-harness invocation does not demonstrate a model refusal or every IAM
boundary. Historical evidence does not establish acceptance for a new application.

Missing origin, timing or usage fields stay unknown. Reported harness tokens are
partial usage observations, not a complete AWS bill. Dashboard recovery duration
measures incident creation to recorded verification, not the full outage.
