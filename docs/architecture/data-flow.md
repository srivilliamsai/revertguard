# Data flow

## Inputs and outputs

| Data                   | Input                                                               | Processing and destination                                                                                    |
| ---------------------- | ------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------- |
| Authenticated identity | Cognito browser session                                             | Gateway and API authorize requests. The owner identity scopes records and decisions                           |
| Failure signal         | Registered CloudWatch alarm, CodePipeline event, or operator report | Validated admission writes an incident, allowance debit, and durable job                                      |
| Deployment evidence    | Provider state, recent bounded logs, and the pinned runbook         | Redacted and screened before model use. Approved evidence is attached to the incident                         |
| Recommendation         | Managed harness response                                            | Screening and schema checks precede the controller's decision on proposal eligibility                         |
| Operator decision      | Decision value and displayed action hash                            | Written separately from the execution claim. The executor reads the current provider revision before dispatch |
| Reporting              | Indexed owner records                                               | Bounded aggregation, pagination, stored health, and allowlisted CSV or JSON exports                           |
| Public proof           | Reviewed static evidence files                                      | Served with the public frontend independently of private workflow data                                        |

Dashboard rendering uses stored observations. An operator can request a fresh observation through the [health-check API](../api/health-check-api.md). CSV and JSON exports omit free-text incident descriptions, logs, owner identifiers, and approval hashes.

[Reading and retention rules](../OPERATIONS.md#data-handling-and-retention) · [Security architecture](security-architecture.md)
