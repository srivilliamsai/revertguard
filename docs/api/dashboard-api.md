# Dashboard API

| Method and route                     | Use                                                          |
| ------------------------------------ | ------------------------------------------------------------ |
| `GET /api/dashboard`                 | Summary, recorded service health, usage, and attention items |
| `GET /api/dashboard/incidents`       | Filtered and paginated incident history                      |
| `GET /api/dashboard/report`          | Download an allowlisted CSV or JSON report                   |
| `POST /api/dashboard/health-refresh` | Explicit observation for a selected service                  |

## Filters and history

The reporting `range` accepts `24h`, `7d`, or `30d`, defaulting to `7d`. History also accepts `all`. Omit `project_id` for the combined owner view. For one service, use the ID returned by the dashboard, such as `sandbox:checkout-dev` or `project:<id>`.

History accepts `status`, `q`, `cursor`, and `limit`. Its API limit defaults to 20 and accepts 1 through 100. The browser requests ten records per page. Continue with the returned `next_cursor` and the same filters. If the cursor expires or becomes invalid, start that filtered request again.

## Reports

Exports accept a period, optional project, and `format=json` or `format=csv`. The report covers up to 500 indexed records. Incident history search and outcome filters apply to the history list. Exports use an allowlist of fields to keep descriptions, logs, owner references, and approval material out of the download.

A reported recovery duration spans incident creation to recorded verification. Treat incomplete token observations and coverage fields as limits on reporting.

[Dashboard route code](../../backend/revertguard/dashboard_api.py) · [Read service health](health-check-api.md)
