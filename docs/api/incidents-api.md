# Incidents API

The built-in checkout deployment uses the root incident routes. Registered projects use the same workflow under `/api/projects/{project_id}/recovery`.

| Method and route                                                         | Result                                                                                            |
| ------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------- |
| `GET /api/incidents`                                                     | Built-in incident history for the authenticated owner                                             |
| `GET /api/incidents/{incident_id}`                                       | Incident, summary, status, evidence, proposal, execution, and ordered audit events                |
| `GET /api/incidents/{incident_id}/events`                                | Audit events after the optional integer `after` cursor                                            |
| `GET /api/stats`                                                         | Built-in counts for investigations, pending approvals, verified recoveries, and blocked incidents |
| `GET /api/projects/{project_id}/recovery/incidents`                      | Incident list for the owned project                                                               |
| `GET /api/projects/{project_id}/recovery/incidents/{incident_id}`        | The selected project incident                                                                     |
| `GET /api/projects/{project_id}/recovery/incidents/{incident_id}/events` | Audit events after the optional cursor for that incident                                          |
| `GET /api/projects/{project_id}/recovery/stats`                          | Counts for the selected project                                                                   |

Use `/api/dashboard/incidents` for filtered, paginated reporting. The event cursor uses the event ID, with a default of zero. A read of an authorized incident can record stale-proposal handling or reconcile a previously dispatched recovery.

[Investigation](investigation-api.md) · [Decision submissions](approval-api.md) · [Incident state machine](../architecture/state-machine.md)
