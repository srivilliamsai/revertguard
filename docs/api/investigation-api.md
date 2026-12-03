# Investigation API

| Method and route                                     | Target                                 |
| ---------------------------------------------------- | -------------------------------------- |
| `POST /api/incidents`                                | The built-in `checkout-dev` deployment |
| `POST /api/projects/{project_id}/recovery/incidents` | The owned project's registered target  |

Supply `description` with 5 to 2,000 characters. For the built-in deployment, `target_id` defaults to `checkout-dev`. For a registered project, supply its exact `target_id`. The local built-in contract accepts a simulator `scenario`. The cloud built-in request contains the target and description.

A successful admission returns `202 Accepted` and an incident record. Use its ID to follow the investigation. The cloud service persists a durable outbox job when it admits the incident. A healthy running release can produce `no_action`, while uncertain deployment state can produce `needs_review`.

A cloud submission can include `Idempotency-Key`. Use a fresh printable ASCII key of 16 to 128 characters for a new incident. Reuse that key and the same request body after an uncertain response. A matching retry returns the recorded incident with a single allowance charge. A different payload under the same scoped key conflicts.

Configured failure signals use event-source validation and a deduplication receipt. A rejected or exhausted admission sends the caller to the relevant [error handling](error-handling.md) path.

[Read incident progress](incidents-api.md) · [Integration tests](../testing/integration-tests.md)
