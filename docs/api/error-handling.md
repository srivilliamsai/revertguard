# API error handling

Domain errors use a machine-readable `code` and a human-readable `detail`. FastAPI request validation returns its `detail` list. API Gateway can return an authentication error before the request reaches the application.

| Example status and code                                             | Caller action                                                                                                   |
| ------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------- |
| `400 invalid_cursor` or `idempotency_key`                           | Refresh the history request or correct the request key                                                          |
| `401 sign_in_required`                                              | Sign in privately. If access is pending, obtain owner approval and sign in again                                |
| `403 target_denied`                                                 | Verify the exact registered target                                                                              |
| `404 incident_not_found` or `project_not_found`                     | Check the link and signed-in account. Records are owner-scoped                                                  |
| `409 stale_deployment`, `project_changed`, or `connection_inactive` | Inspect current deployment or project readiness before requesting a fresh proposal                              |
| `409 approval_used` or `proposal_inactive`                          | Read the existing incident and decision                                                                         |
| `410 approval_expired`                                              | Review current state and investigate again if needed                                                            |
| `429 health_throttled`                                              | Wait for the cooldown and request a new observation                                                             |
| `429 run_limit`                                                     | Review existing incidents or ask the AWS owner about the investigation allowance                                |
| `503 deployment_unavailable` or `recovery_paused`                   | Review the provider or owner pause state. Retry an idempotent submission with its original key when appropriate |

An uncertain execution needs read-only reconciliation. Preserve the incident and provider outcome for the operator before starting another action.

[Troubleshooting](../operations/troubleshooting.md) · [Retry behavior](investigation-api.md)
