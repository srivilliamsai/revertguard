# AI architecture

The investigation worker invokes the Amazon Bedrock AgentCore managed harness. The AWS stack configures Nova 2 Lite and three Gateway tools for deployment state, recent errors, and the approved runbook. The worker uses a bounded evidence bundle and validates the returned recommendation against the application contract.

```mermaid
flowchart TD
  accTitle: Evidence and enforcement around the investigator
  accDescr: Guardrails screen the request and evidence. The harness reads approved tools. The controller verifies the recommendation before presenting a proposal.
  Intake["Incident request"] --> Screen["Request and evidence screening"]
  Screen --> Worker["Investigation worker"]
  Worker --> Harness["AgentCore managed harness"]
  Harness --> Model["Nova 2 Lite"]
  Harness --> Gateway["AgentCore Gateway"]
  Gateway --> Reads["Deployment state, recent errors, and approved runbook"]
  Harness --> Decision["Screened and validated recommendation"]
  Decision --> Controller["Controller checks target, revision, health, and evidence"]
  Controller --> Outcomes["No action, needs review, or exact approval proposal"]
```

The worker validates the response with a strict Pydantic schema. A rollback recommendation must agree with the registered known-good version, expected deployment state, approved evidence, and preflight checks. An operator approves the resulting application proposal through the separate [decision API](../api/approval-api.md). AWS writes belong to the executor role.

The simulator uses a deterministic investigator. Reported Bedrock tokens in an incident reflect provider observations available for that run. Use billing records for cost attribution.

[Harness implementation](../../backend/revertguard/cloud/harness.py) · [Guardrails and hooks](../security/agent-guardrails.md)
