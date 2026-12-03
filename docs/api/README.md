# API documentation

The browser uses the same-origin `/api` path. The simulator and AWS deployment have separate generated contracts and authentication.

| Guide                                 | Use it for                                                 |
| ------------------------------------- | ---------------------------------------------------------- |
| [OpenAPI](openapi.md)                 | Versioned schemas and contract checks                      |
| [Authentication](authentication.md)   | Cognito access tokens, local sessions, and owner isolation |
| [Incidents](incidents-api.md)         | Incident lists, records, events, and statistics            |
| [Investigation](investigation-api.md) | Asynchronous submission and idempotency                    |
| [Approvals](approval-api.md)          | Exact operator decisions and execution status              |
| [Projects](projects-api.md)           | Connections, releases, revisions, and setup plans          |
| [Dashboard](dashboard-api.md)         | Metrics, allowance, history cursors, and exports           |
| [Health checks](health-check-api.md)  | API health and explicit service observations               |
| [Errors](error-handling.md)           | Response shapes and safe retries                           |
| [Examples](examples.md)               | Loopback requests for a complete simulator investigation   |

Cloud protected routes require a valid operator token. Project and incident routes enforce ownership on the server. Public health, registration availability, and the static Evidence page have separate access rules.
