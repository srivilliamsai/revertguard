# Troubleshooting

| Symptom                                     | What to check                                                                                                                                 |
| ------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------- |
| RevertGuard returns to sign-in              | Continue in the same tab. Complete Cognito sign-in and MFA, then reopen the exact protected link if needed                                    |
| Waiting for owner approval                  | Ask the owner to approve the verified account in the operators group. Use **Sign in again** after approval                                    |
| Approval controls are unavailable           | Open the exact pending incident from Dashboard. Check the deadline, pause message, and deployment revision                                    |
| A proposal expired or was blocked           | Inspect the current deployment. Start a fresh investigation if the service still needs recovery and allowance is available                    |
| Recovery says **Needs review**              | Read Activity, the recorded execution, and provider state. An authenticated read can reconcile a previously accepted change after propagation |
| A connection is inactive                    | Check its saved healthy release, reviewed binding, health observations, and required AWS permissions                                          |
| Cloud health checks are throttled           | Wait for the cooldown and retry the explicit health check                                                                                     |
| The investigation allowance is exhausted    | Review existing records and confirm the allowance with the deployment owner                                                                   |
| The local browser suite cannot start        | Check whether a local development or preview server is occupying ports 5187, 8187, or 4173                                                    |
| A verified release reports mismatched bytes | Compare the exact CI package, submitted change set, stack status, and public revision markers                                                 |

Share the incident identifier, UTC timestamp, observed status, and applicable platform with the owning operator. Keep tokens and raw operational evidence in the protected owner-controlled workflow.

[User manual](../USER-MANUAL.md) · [API errors](../api/error-handling.md) · [AWS operations](../OPERATIONS.md)
