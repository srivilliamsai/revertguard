# Recovery sequence diagram

The sequence follows a CloudWatch alarm or CodePipeline failure admitted for a connected target. A manual report starts at the same investigation admission boundary.

```mermaid
sequenceDiagram
  accTitle: Failure signal through verified recovery
  participant S as Failure source
  participant A as RevertGuard API and receiver
  participant D as DynamoDB and outbox
  participant I as Investigation worker
  actor O as Workspace operator
  participant E as Rollback executor
  participant T as Deployment provider
  S->>A: Configured event
  A->>D: Admit incident, receipt, allowance, and outbox job
  D-->>I: Investigation queue delivery
  I->>I: Read, screen, and validate evidence and recommendation
  I->>D: Store revision-bound proposal
  O->>A: Approve the displayed action hash
  A->>D: Record decision, lock, and execution job
  D-->>E: Execution queue delivery
  E->>D: Consume decision through a separate atomic claim
  E->>T: Recheck deployment and apply the approved revision change
  E->>T: Verify restored version and health
  E->>D: Record outcome and release lock when verified
  O->>A: Open the incident and review checks
```

A healthy running release can end the investigation with no action. If the provider write succeeds before the new version is visible to health probes, a subsequent authenticated read can reconcile the outcome. It verifies the already accepted change while preserving the initial audit entry.

[State transitions](state-machine.md) · [Rollback workflow](rollback-workflow.md)
