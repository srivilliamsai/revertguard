# Security architecture

Security decisions sit at the boundary that owns the action. The API authenticates the operator and scopes private records. The investigator can read approved evidence. The executor can claim and execute a validated recovery for an exact deployment.

```mermaid
flowchart LR
  accTitle: RevertGuard trust boundaries
  accDescr: A browser token passes the JWT authorizer and owner check. Untrusted evidence passes screening and a read-only harness. A verified decision reaches a scoped executor.
  Browser["Operator browser"] --> Auth["JWT and operator validation"]
  Auth --> Owner["Owner-scoped API"]
  External["Provider logs and incident text"] --> Guard["Guardrails and redaction"]
  Guard --> Harness["Read-only managed harness"]
  Harness --> Controller["Proposal validation"]
  Owner --> Decision["Immutable approval decision"]
  Controller --> Decision
  Decision --> Claim["Separate execution claim"]
  Claim --> Executor["Scoped executor"]
  Executor --> Provider["Registered development or staging target"]
```

| Boundary                     | Enforcement                                                                                        |
| ---------------------------- | -------------------------------------------------------------------------------------------------- |
| Authentication and ownership | Managed login, JWT validation, operator group, and server-derived owner                            |
| Evidence and AI              | Bounded reads, redaction, Guardrails, fixed tools, and schema validation                           |
| Mutation                     | Exact resource permissions, proposal hash, deadline, version, provider revision, and a target lock |
| Storage                      | IAM item-family restrictions, conditional transactions, and encryption                             |
| Publication                  | Static redacted evidence supplied by the reviewed frontend build                                   |

[Threat model](../security/threat-model.md) · [IAM detail](../security/iam-policies.md) · [Authentication](../api/authentication.md)
