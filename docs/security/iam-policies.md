# IAM policies

The deployment identity publishes a reviewed stack. Runtime identities operate only on their assigned paths. The AWS owner reviews the exact connection plan and permission boundary before a new provider binding is deployed.

| Runtime role                | Scope                                                                                             |
| --------------------------- | ------------------------------------------------------------------------------------------------- |
| API                         | Owner-scoped reporting and admission, project metadata, incident records, and immutable decisions |
| Failure receiver            | Registered source validation and scoped incident, receipt, allowance, and outbox admission        |
| Investigator                | Approved project and release reads, incident updates, and harness invocation                      |
| Read tools and safety hooks | Gateway-bound evidence reads, approved runbook access, and Guardrails screening                   |
| Executor                    | Decision read and condition checks, a separate claim, lock updates, and the exact provider action |
| Outbox dispatcher           | Dispatches recorded jobs to their designated queues                                               |

DynamoDB grants constrain both the action and the stage's leading-key families. The API uses limited owner-index projections and base-table reads to confirm owner scope. Investigator writes cover incident records. Executor writes cover execution claims and scoped operational records. The original decision remains a separate immutable record.

Review the exact stack and generated policies alongside provider preconditions. For connected ECS and CodeDeploy services, CI uses the scoped deployment guard as part of its own existing deployment permissions.

[State IAM definitions](../../infra/state-access.ts) · [Connection setup](../CONNECTING-PROJECTS.md#setup-in-the-application) · [Security policy](../../SECURITY.md)
