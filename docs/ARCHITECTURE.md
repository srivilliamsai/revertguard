# RevertGuard architecture

## Current local system

```mermaid
flowchart TB
  Browser[React overview and recovery workspace] --> Proxy[Vite same-origin API proxy]
  Proxy --> API[FastAPI: session, ownership, schema validation]
  API --> Store[SQLite: incidents, approvals, locks, audit]
  API --> Investigation[Background investigation task]
  Investigation --> Agent[Deterministic investigator adapter]
  Agent --> Evidence[Bounded synthetic state, logs, approved runbook]
  Investigation --> Proposal[Validated proposal and action hash]
  Proposal --> Store
  API --> Decision[Explicit operator decision]
  Decision --> Store
  Decision --> Executor[Separate recovery executor]
  Executor --> CAS[Transactional revision comparison]
  CAS --> Fixture[Executable local checkout fixture]
  Fixture --> Verify[Checkout, pricing and response-contract checks]
  Verify --> Store
```

## States

Queued → Investigating → Awaiting approval → Executing → Verified.
Alternative states: No change needed, Needs review, Rejected, Expired, Blocked, Failed.
A restart retains the audit record and marks interrupted work Needs review.

## Approval contract

The proposal hash binds its ID, owner, exact target/function/alias/region, old and healthy
versions, expected revision, evidence IDs, runbook version and expiry. The browser may
submit only a decision and that hash. The backend validates ownership and current state.
An identical idempotency key/payload returns the recorded decision; a new decision cannot
reuse a consumed proposal. A lock serializes recoveries for the target.

The executor claims a decision once before calling the deployment adapter. A second
revision check closes the gap between approval and execution. An uncertain response
produces Needs review, without blindly repeating the change. SQLite simulates these
atomic boundaries locally; the AWS adapter enforces them independently with DynamoDB
transactions, a durable outbox, fixed resource bindings and provider preconditions.

## API

| Route                                 | Access              | Purpose                                           |
| ------------------------------------- | ------------------- | ------------------------------------------------- |
| GET /api/health                       | Public              | Explicit local mode and server time               |
| POST /api/local/session               | Local-only          | Start a local operator session                    |
| GET /api/session                      | Operator            | Session information                               |
| DELETE /api/session                   | Local-only          | Revoke the local session                          |
| GET /api/targets                      | Operator            | Approved simulated deployment                     |
| GET /api/stats                        | Operator            | Owner's investigation statistics                  |
| POST /api/incidents                   | Operator            | Start a bounded investigation; HTTP 202           |
| GET /api/incidents                    | Operator            | Owner's local history                             |
| GET /api/incidents/{id}               | Owner               | Incident, evidence, proposal, execution and audit |
| GET /api/incidents/{id}/events?after= | Owner               | Events after the cursor                           |
| POST /api/incidents/{id}/decision     | Owner               | Approve/reject with Idempotency-Key               |
| POST /api/local/deployment/advance    | Operator/local-only | Simulate a conflicting deployment                 |
| POST /api/local/incidents/{id}/expire | Owner/local-only    | Exercise expiry enforcement                       |
| GET /api/replay                       | Public              | Captured local recovery                           |
| GET /api/proof                        | Public              | Actual local evaluation report                    |
| GET /api/dashboard                   | Operator            | Stored owner-scoped metrics and service snapshots |
| GET /api/dashboard/incidents         | Operator            | Bounded filtered history with snapshot cursors    |
| GET /api/dashboard/report            | Operator            | Allowlisted JSON or CSV report                    |
| POST /api/dashboard/health-refresh   | Operator            | Explicit, rate-limited service health observation |

Pydantic models define the backend data contract. The running API exposes OpenAPI.
The local replay contains synthetic data. The public `/proof` page packages separately
labelled, redacted observations; it does not read private APIs or invoke the agent.
The local service refuses nonlocal mode. Cloud authentication uses its separate API
adapter; development sessions and failure-drill routes do not ship as cloud auth.

## Dashboard reporting boundary

The dashboard reads stored records through a separate reporting service. The SQLite
adapter opens incident databases read-only; the AWS adapter queries the owner index,
then rechecks ownership with bounded strongly consistent reads. It never initializes
deployment connectors during rendering, approves proposals or dispatches recovery.
Opening a proposal follows its exact incident URL back to the existing controller.

History pagination binds the owner, filters and observation window to an expiring
cursor. Reports exclude descriptions, logs, owner identifiers and approval hashes.
Older records with missing origin, timing or usage stay unknown. Recovery duration
measures incident creation to recorded verification; it is not measured outage MTTR.
Reported model tokens are partial provider observations, not an AWS billing total.

Health checks require the operator's explicit action and a server-side 30-second
reservation. The response includes its observation time. Rendering uses recorded
health instead of repeatedly probing applications. The public evidence view has no
session polling, private API calls or recovery controls.

## AWS implementation

Cloud adapters are in `backend/revertguard/cloud`; `infra/stack.ts` defines the native
managed harness and service boundaries. The original checkout-dev recovery was
verified in AWS on November 23. Connected-project extensions have separate rollout
gates; see [the delivery record](DELIVERY-2026-11-26.md) and
[connection architecture and setup](CONNECTING-PROJECTS.md). A locally simulated or
mocked connector is not evidence of a live AWS recovery on that platform.

```mermaid
flowchart TB
  Public[Public visitors] --> CDN[CloudFront and private S3: static redacted evidence]
  Operator[Authenticated operator] --> Cognito[Cognito PKCE]
  Operator --> API[API Gateway JWT authorizer and API Lambda]
  API --> Dynamo[DynamoDB: ownership, proposals, approval and audit]
  API --> SQS[Investigation queue]
  SQS --> Worker[Investigation worker]
  Worker --> Harness[AgentCore managed harness]
  Harness --> Model[Nova 2 Lite and Bedrock Guardrails]
  Harness --> Gateway[Gateway IAM and Cedar allowlist]
  Gateway --> Reads[Three scoped read-only tools]
  Worker --> Dynamo
  Dynamo --> Stream[New approval stream]
  Stream --> Executor[Restricted rollback executor]
  Executor --> Lambda[One sandbox Lambda dev alias]
  Executor --> Dynamo
```

The cloud harness has an exact tool allowlist; no shell, filesystem, arbitrary URLs or
runtime-command API. It cannot create approvals or update aliases. Only the executor
receives UpdateAlias permission, scoped to the dedicated development function.
Lambda authorizes this operation against its function ARN. Configuration and the
authenticated controller require the `dev` alias, with RevisionId used on the API
request. The public replay never invokes the live agent.
