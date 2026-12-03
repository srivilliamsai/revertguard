# Approval API

| Method and route                                                            | Approval scope                          |
| --------------------------------------------------------------------------- | --------------------------------------- |
| `POST /api/incidents/{incident_id}/decision`                                | The built-in deployment                 |
| `POST /api/projects/{project_id}/recovery/incidents/{incident_id}/decision` | The selected owned project and incident |

Submit `decision` as `approve` or `reject` and `action_hash` as the 64-character lowercase hexadecimal value from the displayed proposal. Include the required `Idempotency-Key` header. For a cloud decision, use 16 to 128 printable ASCII characters.

The API returns an incident record. A successful approval requests recovery and can initially return `executing`. Read the same incident to follow verification. A rejection records the decision and ends the proposal.

The application validates owner, hash, expiry, project revision, and current deployment. An identical retry returns the recorded incident. A second distinct decision for the same proposal returns `approval_used`. If the deployment or proposal becomes stale, review the incident before requesting a fresh investigation.

[Approval and claim lifecycle](../architecture/approval-workflow.md) · [Errors](error-handling.md)
