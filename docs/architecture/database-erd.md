# Database entity relationships

The diagram shows logical relationships. Several cloud entities are records in the same DynamoDB table.

```mermaid
erDiagram
  accTitle: Logical relationships among RevertGuard records
  accDescr: An owner has projects and incidents. Projects have saved releases. Incidents can have proposals, decisions, execution claims, and audit events.
  OWNER ||--o{ PROJECT : owns
  OWNER ||--o{ INCIDENT : owns
  PROJECT o|--o{ INCIDENT : scopes
  PROJECT ||--o{ RELEASE : contains
  INCIDENT ||--o| PROPOSAL : includes
  PROPOSAL ||--o| DECISION : receives
  DECISION ||--o| EXECUTION_CLAIM : consumed_by
  INCIDENT ||--o{ AUDIT_EVENT : contains
  INCIDENT ||--o{ OUTBOX_JOB : queues
```

## Cloud persistence

| Record family                    | Purpose                                                                                                         |
| -------------------------------- | --------------------------------------------------------------------------------------------------------------- |
| Incident and embedded proposal   | Owner, evidence, recommendation outcome, proposed change, execution result, and audit events                    |
| Project and release              | Reviewed deployment binding, configuration revision, selected healthy release, and immutable release references |
| Decision and execution claim     | Separate records matching the proposal hash, owner, and decision version                                        |
| Lock                             | Serializes recovery or coordinated deployment for the target                                                    |
| Outbox job and admission receipt | Durable queue dispatch and deduplication of repeated submissions or failure signals                             |
| Budget and recovery control      | Shared investigation admission and owner pause control                                                          |
| Signup ledger                    | Registration reservations and the rollout cap, held in a separate table                                         |

State uses a partition key and a secondary owner index. Connected incident and workflow records are scoped by project key. Strong base-table reads recheck the owner for indexed views.

SQLite represents the simulator's equivalent workflow and deployment records. A database restore also requires reconciliation of identity, queued work, and locks.

[Store implementation](../../backend/revertguard/cloud/store.py) · [Project scoping](../../backend/revertguard/cloud/project_store.py) · [Recovery design](disaster-recovery.md)
