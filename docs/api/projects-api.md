# Projects API

All listed operations require an operator. Project IDs, release IDs, and incident IDs are scoped to the authenticated owner.

| Method and route                                  | Purpose                                                     |
| ------------------------------------------------- | ----------------------------------------------------------- |
| `GET /api/projects`                               | List your connections                                       |
| `POST /api/projects`                              | Register a project. Returns `201 Created`                   |
| `GET /api/projects/{project_id}`                  | Read connection, state, and current project revision        |
| `GET /api/projects/{project_id}/releases`         | List saved release references                               |
| `POST /api/projects/{project_id}/releases`        | Save an immutable artifact reference. Returns `201 Created` |
| `POST /api/projects/{project_id}/healthy-release` | Select and verify a saved release                           |
| `POST /api/projects/{project_id}/pause`           | Pause admission and new decisions for the connection        |
| `POST /api/projects/{project_id}/resume`          | Resume the reviewed connection                              |
| `GET /api/projects/{project_id}/connection-plan`  | Obtain the plan for private owner review                    |
| `POST /api/projects/{project_id}/local/failure`   | Simulate a registered failure signal in local mode          |

Selecting a healthy release takes `release_id` and `expected_revision`. Pause and resume take `expected_revision`. Re-read the project after a conflict and inspect its current configuration before retrying. The setup plan records what the owner needs to deploy. AWS access is established by a reviewed resource binding and IAM setup.

Project recovery routes use `/api/projects/{project_id}/recovery/targets`, `stats`, and `incidents` under the common recovery prefix. A healthy release and active connection are required for new recovery work. See [incident history](incidents-api.md), [investigation](investigation-api.md), and [approval](approval-api.md) for the full route patterns.

[Connection setup and release fields](../CONNECTING-PROJECTS.md) · [Project API implementation](../../backend/revertguard/project_api.py)
