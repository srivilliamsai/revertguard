# Integration tests

The Python integration suites exercise shared routes and recovery services through FastAPI and deterministic storage or SDK boundaries. Infrastructure tests assert the policies and resources produced by CDK.

| Area                              | Tests                                                                                                                                                                                      |
| --------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Local API and workflow            | [API](../../backend/tests/test_api.py), [recovery service](../../backend/tests/test_service.py), [characterization](../../backend/tests/test_characterization.py)                          |
| Cloud state machine and admission | [cloud recovery](../../backend/tests/cloud/test_service.py), [failure events](../../backend/tests/cloud/test_failure_events.py), [handlers](../../backend/tests/cloud/test_handlers.py)    |
| Project and connector contracts   | [projects](../../backend/tests/cloud/test_projects.py), [adapters](../../backend/tests/test_recovery_adapters.py), [deployment guard](../../backend/tests/cloud/test_deployment_guard.py)  |
| Auth and reporting                | [cloud boundaries](../../backend/tests/cloud/test_boundaries.py), [registration](../../backend/tests/cloud/test_registration.py), [dashboard](../../backend/tests/cloud/test_dashboard.py) |
| Infrastructure and packaging      | [stack assertions](../../infra/stack.test.ts), [backup template](../../infra/backup.test.ts), [release artifact](../../backend/tests/cloud/test_release_artifact.py)                       |

```sh
npm run test:api:core
npm run test:recovery
```

The first command excludes the cloud test directory. The second runs the cloud regressions and infrastructure assertions. Validate deployment permissions and actual recovery outcomes separately with the AWS acceptance guide.

[AWS live validation](aws-live-validation.md) · [API contracts](../api/openapi.md)
