# Agent Guardrails

RevertGuard screens the incident request, collected evidence, and final recommendation. The managed harness has three read tools for deployment state, recent errors, and an approved runbook.

| Checkpoint           | Enforcement                                                                                 |
| -------------------- | ------------------------------------------------------------------------------------------- |
| Before invocation    | Guardrails review the bounded message context                                               |
| Before tool call     | The lifecycle hook checks the Gateway tool type, exact tool name, and approved target input |
| After tool call      | The hook validates successful tool identity and screens the result                          |
| After recommendation | The application validates the screened output against its schema and deployment rules       |

Malformed or truncated hook context, an unknown hook event, screening failure, and unexpected tool results deny the operation. The recommendation schema permits rollback, no action, or manual review. The controller decides whether a proposal is eligible and binds it to a specific deployment revision. The human decision and separate executor enforce the recovery action.

[Hook implementation](../../backend/revertguard/cloud/hooks.py) · [Guardrail adapter](../../backend/revertguard/cloud/guardrails.py) · [Adversarial tests](adversarial-testing.md)
