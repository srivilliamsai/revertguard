# Low-level design

RevertGuard keeps presentation, API contracts, authorization, provider operations, and reporting in separate modules.

| Component                              | Entry point                                                                                                                          | Responsibility                                                                            |
| -------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------ | ----------------------------------------------------------------------------------------- |
| React workspace                        | [App.tsx](../../web/App.tsx)                                                                                                         | Loads the selected incident and sends an explicit decision with the displayed action hash |
| Simulator API                          | [api.py](../../backend/revertguard/api.py)                                                                                           | Local session cookie, route validation, and background recovery work                      |
| Cloud API                              | [cloud/api.py](../../backend/revertguard/cloud/api.py)                                                                               | Gateway JWT claims, Cognito scope, and operator routes                                    |
| Cloud recovery controller and executor | [cloud/service.py](../../backend/revertguard/cloud/service.py)                                                                       | Proposal validation, decision, claim, dispatch, and reconciliation                        |
| Cloud persistence                      | [cloud/store.py](../../backend/revertguard/cloud/store.py), [project_store.py](../../backend/revertguard/cloud/project_store.py)     | Conditional transactions, owner lookups, and project-scoped keys                          |
| Actuator                               | [cloud/target.py](../../backend/revertguard/cloud/target.py), [recovery_adapters.py](../../backend/revertguard/recovery_adapters.py) | Provider reads, release validation, revision checks, and rollback                         |
| Reporting                              | [dashboard_api.py](../../backend/revertguard/dashboard_api.py), [cloud/dashboard.py](../../backend/revertguard/cloud/dashboard.py)   | Owner-scoped aggregates, pagination, and explicit health refresh                          |
| AWS entry points                       | [cloud/handlers.py](../../backend/revertguard/cloud/handlers.py)                                                                     | Lambda handlers for HTTP, outbox dispatch, workers, tools, and safety hooks               |

## Atomic boundaries

- Investigation acceptance writes the incident, allowance debit, outbox job, and applicable idempotency receipt in one transaction.
- Approval records an immutable decision and queues execution with a target lock.
- The executor transaction records a separate claim and verifies the decision version. The application persists the dispatch phase before requesting a provider change.
- Verified execution writes its result and releases its own lock. An interrupted or uncertain execution keeps the evidence needed for read-only reconciliation.

The local adapter implements its own atomic behavior in SQLite. Cloud roles constrain DynamoDB access by action and item family.

[Approval workflow](approval-workflow.md) · [Data model](database-erd.md) · [IAM policies](../security/iam-policies.md)
