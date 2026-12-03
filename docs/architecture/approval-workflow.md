# Approval workflow

## Propose

The controller creates a time-limited proposal after validating the investigation result. The action hash binds the proposal ID, owner, target, region, deployment unit, before and after versions, expected revision, evidence IDs, runbook version, and expiry. The cloud approval window is five minutes.

## Decide

The signed-in operator opens the exact incident and reviews its details. The request contains an approval or rejection, the displayed action hash, and an idempotency key. The server checks ownership and the active proposal against current provider state.

An identical decision replay returns the recorded outcome. A different request cannot overwrite a recorded decision. A valid approval records the decision and execution job with the target lock. Rejection records the choice without queueing a rollback.

## Execute

The executor verifies the approval and creates a separate claim bound to the decision version. It checks the provider revision and known-good control before dispatch. This separation prevents duplicate queue deliveries from consuming the decision again. If expiry or a revision change invalidates the action before dispatch, the execution stops.

[Decision API](../api/approval-api.md) · [Proposal validation](../../backend/revertguard/cloud/contracts.py) · [Execution implementation](../../backend/revertguard/cloud/service.py)
