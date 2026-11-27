# Reference comparison — November 27, 2026

All 15 listed READMEs and four selected source files were reviewed. This is not
a full security audit of those repositories. Exact README blob versions and
repository license metadata are in [reference-audit.json](reference-audit.json).
No reference application code was copied into RevertGuard.

| Reference | Pattern | RevertGuard comparison and decision |
| --- | --- | --- |
| awslabs/agentcore-samples | Native managed harness | Applied: `HarnessInvestigator` uses `InvokeHarness` with a configured ARN, fresh session and messages. Callers cannot override the model, tools or system prompt. |
| aws-samples/sample-multi-tenant-ai-governance-bedrock-agentcore | Authentication, authorization and audit | Applied: Cognito, scoped Gateway/IAM rules and controller checks are separate. Dashboard presentation grants no authorization. The sample's multi-tenant JWT/Cedar wiring is a different architecture. |
| morganwilliscloud/ai-agent-guardrails | Layered controls | Applied: screening, hooks, fixed tools and independent controller/executor checks. Its Strands Box and shell sandbox are unnecessary for a three-read-tool investigator. |
| swaralichine/aws-support-agent-agentcore | Guarded troubleshooting | Related: pinned runbook and deployment evidence. A Strands agent on Runtime alone is not the managed harness used here. |
| swaralichine/aws-genai-cloud-security-auditor | Deterministic findings before AI explanations | Applied as a principle: target, approval and revision checks stay in code. No account-wide IAM scanner was added. |
| swaralichine/aws-ai-incident-response-agent | Incident guidance | Related: source evidence supports a recommendation. Generated CLI commands do not become executable recovery permissions. |
| swaralichine/aws-genai-support-copilot | Source-grounded support | Related: the bounded runbook provides context. General RAG and arbitrary remediation are outside this job. |
| swaralichine/aws-company-policy-rag-assistant | Approved knowledge and citations | Optional: broader policy retrieval is not a missing competition requirement. Runbook and evidence IDs are pinned. |
| AashimaYuthika/bedrock-guardrails-tool-loop | Input, tool-result and output screening | Applied: all three boundaries are screened; new cloud records retain checkpoint outcomes. Screening intervention or unavailability remains fail-closed. |
| AashimaYuthika/bedrock-converse-tool-use-starter | Argument validation and bounded loops | Conceptual only. GPL-3.0 code was not copied. Managed harness tools replace the need for an application Converse loop. |
| AashimaYuthika/bedrock-titan-embeddings-semantic-search | Small-corpus retrieval | Optional: vector search is unnecessary for the fixed approved procedure. |
| AashimaYuthika/bedrock-prompt-management-python | Immutable prompt promotion | Related: harness, runbook and Guardrail versions belong in release evidence. A separate prompt-management service is unnecessary here. |
| AashimaYuthika/bedrock-data-automation-pdf-quickstart | PDF scaffolding | Not applicable: the reviewed README contains only a title; RevertGuard does not process PDFs. |
| aws-samples/sample-multi-agent-customer-service-for-bedrock | Agents-as-tools | Intentionally different: one defined job and fixed tools. More agents or long-term memory would expand scope without improving authorization. |
| catchmeraman/LLMOps-Pipeline-AgentCore | Evaluation and telemetry | Apply the testing principle, not its invocation code. Its reviewed runtime parameters fail the installed SDK contract and do not demonstrate `InvokeHarness`. |

## Selected source versions

| Repository / path | Blob SHA |
| --- | --- |
| agentcore-samples / `01-features/01-harness/00-getting-started/getting_started.py` | `3fe8719d0486339664ce9b4a03bdf14f85aa8fca` |
| governance sample / `infra/gateway/stack.py` | `c47d5fb24e009c2b4ad99a6cd87d8e4895cbd539` |
| guardrails-tool-loop / `guardrail.py` | `53bde2fe38ae79ee923478aa20b26bbdb205b3c9` |
| LLMOps-Pipeline-AgentCore / `harness.py` | `fa600d3947e89efdf76f73b6a9d964ebdee403a2` |

Offline botocore validation shows `InvokeAgentRuntime` requires `agentRuntimeArn`
and `payload`. The LLMOps sample instead supplies `agentRuntimeId`,
`agentRuntimeEndpointName`, `sessionId` and `inputText`. RevertGuard's native
invocation matches the installed `InvokeHarness` contract and official example.

`UNVERIFIED` license metadata is not permission to reuse code. MIT/MIT-0/Apache
references retain their own terms. RevertGuard uses MIT for its original code;
fonts, icons, dependencies and development skills retain their attribution.
Personal eligibility and prior-publication status remain entrant confirmations.
