# Health-check API

| Method and route                                  | Meaning                                                                                   |
| ------------------------------------------------- | ----------------------------------------------------------------------------------------- |
| `GET /api/health`                                 | Public API status, runtime mode, and server time. Cloud mode reports the release revision |
| `GET /api/targets`                                | Deployment observation for the built-in checkout target                                   |
| `GET /api/projects/{project_id}/recovery/targets` | Deployment observation for the active owned connection                                    |
| `POST /api/dashboard/health-refresh`              | Explicit recorded service observation for an operator                                     |

The public health response establishes API reachability. Use service observations and recorded checks to establish the connected application's health. The health refresh body accepts a dashboard `project_id`. It defaults to `sandbox:checkout-dev` and enforces a 30-second cooldown. A throttled request returns `429` with `Retry-After: 30`.

Application probes are read-only and verify the intended release as well as response fields. The checkout fixture verifies checkout behavior, pricing, and the response contract. Connected HTTP checks require public HTTPS JSON endpoints and version-bound responses. Follow the [connection requirements](../CONNECTING-PROJECTS.md#application-preparation) for each supported provider.

[Dashboard reports](dashboard-api.md) · [Health endpoint tests](../../backend/tests/test_health.py)
