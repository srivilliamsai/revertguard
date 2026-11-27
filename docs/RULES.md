# RevertGuard rules and enforcement

The agent investigates one failure and recommends a bounded recovery. An authenticated
controller and executor decide whether a change is authorized. The default app is a
deterministic local simulation; cloud mode uses the native AgentCore managed harness.

| Plain-language rule | Enforcement | Verification scope |
| --- | --- | --- |
| Only approved development or staging connections can change. Production is outside the job. | Built-in checkout-dev binding; reviewed owner-bound manifests; target/region/resource allowlists; scoped IAM and Gateway policy. Registration grants no access. | Local/SDK boundary tests and offline CDK assertions. Recorded live checkout-dev acceptance; other provider live acceptance is pending. |
| The agent may read deployment state, recent errors and the approved runbook. It cannot approve or execute. | Three fixed native tools, restricted configuration, fail-closed hooks and separate API/investigator/executor IAM roles. | Harness and hook contracts, infrastructure assertions and the recorded native-harness AWS recovery. |
| A signed-in person must approve the exact action. Chat text is not approval. | Cognito identity, ownership, exact target/versions/revision/runbook binding, immutable action hash and independent decision endpoint. | Authorization tests and recorded authenticated approval. |
| Approval expires after five minutes and can be used once. | Backend time checks at decision and execution; conditional transaction, immutable decision and idempotency key. TTL cleanup is separate from authorization. | Expiry, reuse and concurrency tests. Live expired attempt stayed unchanged; successful approval was consumed once. |
| A deployment change invalidates the proposal. | Fresh authoritative checks and Lambda revision comparison. Coordinated provider adapters require a shared deployment lease. | Stale-revision and deployment-guard tests; recorded live Lambda revision checks. |
| Untrusted text cannot grant permissions. | Request/evidence/response Guardrails, Gateway/hooks, strict recommendation schema and independent target/approval checks. | Five deployed adversarial requests were blocked during request screening on November 27. No native harness invocation, proposal, execution or alias change occurred. Local injection fixtures and SDK boundary tests remain separate evidence. |
| An uncertain execution stops automatic changes. | Durable recovery lock, single dispatch, retained initial result and read-only reconciliation. | Failure tests and recorded AWS reconciliation after delayed verification, without a second rollback dispatch. |
| Dashboard views observe stored facts. | Owner-scoped bounded queries, separate read models and allowlisted reports. Explicit health checks are throttled. | Dashboard isolation, pagination, exports and browser tests; November 27 live dashboard reads and explicit health check passed. |
| Public viewers cannot cause changes. | Static proof page and redacted recorded artifacts; no operator API calls or live mutation controls are needed to view it. | Request-isolation and accessibility tests. The proof view is deployed; competition entry submission remains pending. |

## Evidence labels

- **Local simulation:** eight deterministic adversarial fixtures and a simulated
  recovery replay from `npm run evaluate`. These do not prove live AWS controls.
- **SDK-mocked/offline:** controller, IAM-document and CDK tests validate local
  contracts, not live service authorization.
- **Recorded AWS acceptance:** the November 26 checkout-dev recovery used a real
  CloudWatch signal, native harness, authenticated approval, v9-to-v8 change and
  three independently checked probes. The proof page publishes a redacted record.
- **Standalone Guardrails screening:** historical component checks are separate
  from a complete deployed investigation.
- **November 27 deployed-system stress cases:** all five reviewed prompts, including
  injection, were blocked by request Guardrails. Each observation confirms no proposal,
  execution or alias change. These cases did not invoke the native harness and do not
  establish its response to the same prompts or exercise every IAM boundary live.

New cloud records retain incident origin, screening outcomes, reported harness usage
and timestamped deployment observations. Legacy missing values remain unknown.
Reported tokens are not complete AWS billing. Dashboard recovery duration measures
creation-to-verification, not full-outage MTTR.

The [official competition criteria](https://builder.aws.com/build/hackathons/61c39fba-1383-37e7-bd5c-3f9d889d89fc/agents-your-rules-bedrock-managed-agents-build)
require rules, enforcement, five adversarial attempts including injection, observed
outcomes, and a build story with a repository or demo and a running-agent screenshot.
Eligibility, original unpublished work and final submission are entrant confirmations.
No simulator result is promoted to cloud acceptance.
