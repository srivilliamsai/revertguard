# Incident state machine

The API returns the state values from the [Incident model](../../backend/revertguard/models.py). Workspace translates them into operator-facing labels.

```mermaid
stateDiagram-v2
  accTitle: RevertGuard incident lifecycle
  accDescr: Investigation can produce a pending proposal, no action, review, a blocked state, or failure. Approval can lead to execution and verified recovery.
  [*] --> queued
  queued --> investigating
  investigating --> awaiting_approval
  investigating --> no_action
  investigating --> needs_review
  investigating --> blocked
  investigating --> failed
  awaiting_approval --> executing: valid approval
  awaiting_approval --> rejected: operator rejects
  awaiting_approval --> expired: deadline passes
  awaiting_approval --> blocked: reviewed state changes
  executing --> verified: restored version passes checks
  executing --> blocked: guard or precondition fails
  executing --> expired: expiry before dispatch
  executing --> needs_review: interrupted or uncertain
  needs_review --> verified: read-only reconciliation
```

**Awaiting approval** means a proposal is recorded. A separate approval gate can suspend its controls if recovery is paused or current provider state is unavailable. The controller checks expiry and revision at decision time and the executor checks again before dispatch.

Timed leases support detection and reconciliation of interrupted work. An undispatched execution can be closed with its own checked lock. An uncertain provider write retains its record and requires verification before another mutation. The incident audit trail preserves the original outcome when a later observation verifies recovery.

[Approval workflow](approval-workflow.md) · [Troubleshooting](../operations/troubleshooting.md)
