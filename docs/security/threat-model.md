# Threat model

The assets are operator sessions, owner-scoped incidents, deployment evidence, approval decisions, release references, and the ability to mutate an approved deployment.

| Threat                                     | Control                                                                                 | Verification                                  |
| ------------------------------------------ | --------------------------------------------------------------------------------------- | --------------------------------------------- |
| Access to another owner's records          | Trusted JWT claims or a local session plus explicit ownership checks                    | API and dashboard owner-isolation regressions |
| Untrusted text steers a model or tool call | Redaction, Guardrails, fixed tools, and controller validation                           | Screening and hook tests                      |
| Replayed or forged decision                | Action hash, owner check, expiry, idempotency, and a separate execution claim           | Decision and concurrency tests                |
| Deployment changes during approval         | Fresh provider observation, revision binding, and conditional writes or a shared guard  | Stale deployment and adapter tests            |
| Retry duplicates a deployment mutation     | Durable dispatch state, single-use claim, target lock, and read-only reconciliation     | Retry and interrupted execution tests         |
| Sensitive records appear in public output  | Export allowlist, static redacted evidence, and indexed-file checks                     | Public evidence and dashboard tests           |
| Deployment differs from tested source      | Verified artifact, reviewed CloudFormation change set, and post-release hash comparison | Release package and infrastructure checks     |

Review each live binding against the assumptions of its provider adapter. AWS owners and deployment administrators control infrastructure and IAM. ECS and CodeDeploy depend on coordinated deployment writers. Independent backups and a rehearsed restore are separate operational controls.

[Security architecture](../architecture/security-architecture.md) · [Security policy](../../SECURITY.md) · [Test strategy](../testing/test-strategy.md)
