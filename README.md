# RevertGuard

RevertGuard investigates failed AWS deployments, proposes a specific healthy release,
and verifies recovery after an operator approves the exact rollback.

[Live demo](https://d2djp5uky1a2hf.cloudfront.net) ·
[Recorded evidence](https://d2djp5uky1a2hf.cloudfront.net/proof) ·
[User manual](docs/USER-MANUAL.md)

## How it works

1. A configured CloudWatch alarm, CodePipeline failure, or operator report starts an investigation.
2. Amazon Bedrock AgentCore reads the current deployment, bounded application logs, and the approved runbook. Bedrock Guardrails screen the request, evidence, and recommendation.
3. The controller can propose an exact rollback when the evidence supports a regression. The operator reviews the target, versions, deployment revision, and expiry.
4. A separate executor claims the authenticated approval once, checks that the deployment still matches it, restores the saved release, and verifies health.

```mermaid
flowchart LR
  accTitle: RevertGuard recovery path
  accDescr: A configured failure signal starts a read-only investigation. An operator approves an exact proposal. The executor verifies the deployment before restoring and checking the healthy release.
  Failure["Failure signal or operator report"] --> Read["Read-only investigation"]
  Read --> Proposal{"Eligible rollback?"}
  Proposal -->|No| Review["No action or operator review"]
  Proposal -->|Yes| Approval["Exact operator approval"]
  Approval --> Execute["Single-use execution with revision check"]
  Execute --> Health["Verify restored release and record outcome"]
```

The published AWS example shows the Checkout API returning from Lambda v9 to v8.
Its checkout, pricing, and contract checks passed on v8. The Evidence page dates
that result and identifies the separate request-screening and simulator evidence.
[Live validation and evidence scope](docs/testing/aws-live-validation.md)

## Supported deployments

A project represents one reviewed development or staging deployment.

| Platform               | Recovery unit                                                        |
| ---------------------- | -------------------------------------------------------------------- |
| AWS Lambda             | Published function version behind a registered alias                 |
| Amazon ECS             | Saved task definition with digest-pinned images on a rolling service |
| EC2 through CodeDeploy | Versioned application bundle for an in-place deployment group        |
| S3 through CloudFront  | Sealed website release prefix and pinned asset manifest              |

Register the exact provider resources, save an immutable healthy release, and
configure read-only health checks. The AWS owner reviews and activates the
connection. ECS and CodeDeploy also require coordinated deployment writers.
[Connect an application](docs/CONNECTING-PROJECTS.md)

## Use RevertGuard

| View      | What you can do                                                                  |
| --------- | -------------------------------------------------------------------------------- |
| Dashboard | Check recorded health, see pending approvals, filter history, and export reports |
| Workspace | Investigate a failure and review its evidence, proposal, and execution result    |
| Projects  | Register deployment resources, save releases, and manage connection readiness    |
| Evidence  | View redacted recovery and screening results without signing in                  |

New cloud accounts need owner approval before they can enter the workspace.
Existing operators can sign in from the home page or a protected incident link.
[Sign-in and recovery steps](docs/USER-MANUAL.md)

## Run the simulator

Install Node.js 22.12 or later, Python 3.14, and uv.

```sh
npm ci
uv sync --frozen --extra cloud
npm run dev
```

Open <http://127.0.0.1:5187>, choose **Open dashboard**, then use **Workspace** to
practice an investigation and approval. The simulator uses deterministic evidence
and a local test deployment. For your own AWS development environment, follow the
[deployment guide](docs/operations/deployment-guide.md).

## Documentation

| Area                      | Guide                                                                                                                                                                                                                  |
| ------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Design and implementation | [Architecture](docs/architecture/README.md), [high-level design](docs/architecture/HLD.md), [low-level design](docs/architecture/LLD.md)                                                                               |
| API                       | [Authentication, endpoints, and examples](docs/api/README.md)                                                                                                                                                          |
| Security                  | [Threat model](docs/security/threat-model.md), [IAM](docs/security/iam-policies.md), [Guardrails](docs/security/agent-guardrails.md), [adversarial testing](docs/security/adversarial-testing.md)                      |
| Testing                   | [Test strategy](docs/testing/test-strategy.md), [AWS live validation](docs/testing/aws-live-validation.md)                                                                                                             |
| Operations                | [Deployment](docs/operations/deployment-guide.md), [monitoring](docs/operations/monitoring-guide.md), [backup and recovery](docs/operations/backup-recovery.md), [troubleshooting](docs/operations/troubleshooting.md) |
| Contributors              | [Development guide](docs/DEVELOPMENT.md), [verified releases](docs/RELEASE.md), [references and third-party licenses](docs/REFERENCES.md)                                                                              |

## Verification

GitHub Actions checks application and API behavior, recovery conformance, and
both browser suites. CodeQL scans Python, JavaScript/TypeScript, and workflows.
The supply-chain job checks dependencies and OpenSSF Scorecard.
[Functional CI](https://github.com/srivilliamsai/revertguard/actions/workflows/check.yml) ·
[CodeQL](https://github.com/srivilliamsai/revertguard/actions/workflows/codeql.yml) ·
[Supply-chain reports](https://github.com/srivilliamsai/revertguard/actions/workflows/supply-chain.yml)

## License

[MIT](LICENSE) · Copyright 2026 SRI VILLIAM SAI A.
