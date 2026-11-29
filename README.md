# RevertGuard

RevertGuard investigates AWS deployment failures and prepares a recovery proposal for
an operator to approve. It connects deployment state, application errors and an approved
runbook to a specific healthy release, then verifies the service after recovery.

[Open RevertGuard](https://d2djp5uky1a2hf.cloudfront.net) ·
[Read the user manual](docs/USER-MANUAL.md) ·
[View recorded evidence](https://d2djp5uky1a2hf.cloudfront.net/proof)

## How recovery works

1. **Connect an application.** Register its deployment resources, save an immutable
   healthy release and configure health checks and the required AWS permissions.
2. **Detect a failure.** A configured CloudWatch alarm or CodePipeline event can start
   an investigation. An operator can also describe an incident in Workspace.
3. **Investigate the cause.** Amazon Bedrock runs through the AgentCore managed
   harness with fixed read-only tools for deployment state, recent errors and the
   approved recovery procedure. Guardrails screen request and evidence content.
4. **Review the proposal.** The operator sees the target, environment, versions,
   region, revision and approval expiry before choosing **Approve rollback** or
   **Reject proposal**.
5. **Recover and verify.** A separate executor validates the approval and current
   deployment state, consumes the approval once and checks the recovered service.
   Uncertain results stay available for review instead of triggering another change.

Failure detection can be automatic. A rollback requires an authenticated operator's
approval; the model cannot approve or execute its own recommendation. A failed build
with a healthy running service does not justify a rollback.

## Supported deployments

| Platform                      | Recovery unit                                                   |
| ----------------------------- | --------------------------------------------------------------- |
| AWS Lambda                    | A published function version behind a registered alias          |
| Amazon ECS                    | A saved task definition with pinned container images            |
| EC2 through CodeDeploy        | A versioned application bundle for an in-place deployment group |
| S3 website through CloudFront | A sealed release prefix and pinned asset manifest               |

Connections are limited to reviewed development or staging deployments. Each project
represents one deployment unit. Database migrations, coordinated releases across
multiple services and arbitrary repair scripts are outside the current scope.

Recorded AWS recovery evidence covers the `checkout-dev` Lambda target. Other
connectors need application-specific setup and live validation before use. See
[Connecting projects](docs/CONNECTING-PROJECTS.md) for requirements, including the shared
deployment guard required by ECS and CodeDeploy.

## Use the application

Cloud workspace access requires a Cognito account approved by the owner. When registration is open, five new users can create accounts, verify their email and enroll an authenticator. Existing operators use **Sign in**. After approval and sign-in:

- **Dashboard** shows recorded service health, pending decisions and incident history,
  with search and ten records per page. Choose **All dates** in incident history to
  find older records. Metrics and CSV/JSON exports use the selected period and project
  and cover up to 500 indexed records.
- **Workspace** shows the selected investigation, proposed change and approval
  controls. Deployment fields are readable, with original evidence and logs available
  in expandable sections.
- **Projects** manages application connections, healthy releases, health checks and
  optional failure signals. Registering a project does not grant AWS permissions.

Sign-in opens Dashboard. Protected incident and project links return to the requested
page after authentication. The public Evidence page contains dated, redacted records
and can be viewed without signing in.

New investigations use the configured allowance. When it is exhausted, existing
records remain accessible. See [AWS setup and deployment](docs/AWS-MIGRATION.md) to
configure your own environment, operator access and budget.

## Development

Requirements: Node.js 22.12 or later, Python 3.14 and uv.

```sh
npm ci
uv sync --frozen --extra cloud
npm run dev
```

Open <http://127.0.0.1:5187>. The default development app is a deterministic simulator;
it does not connect to AWS or invoke Bedrock. AWS mode requires separate reviewed
infrastructure and permissions. Keep credentials and deployment outputs out of the
repository. Dependency lockfiles are included for reproducible installs.

## Documentation

- [Connect an application](docs/CONNECTING-PROJECTS.md)
- [AWS setup and deployment](docs/AWS-MIGRATION.md)
- [Architecture and API contracts](docs/ARCHITECTURE.md)
- [Recovery rules and enforcement](docs/RULES.md)
- [Development and contribution guide](docs/DEVELOPMENT.md)
- [References and third-party licenses](docs/REFERENCES.md)

## License

[MIT](LICENSE) · Copyright 2026 SRI VILLIAM SAI A.
