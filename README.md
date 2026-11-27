# RevertGuard

[![Local verification](https://github.com/srivilliamsai/revertguard/actions/workflows/check.yml/badge.svg)](https://github.com/srivilliamsai/revertguard/actions/workflows/check.yml)

Investigate a failed deployment. Approve one exact change. Verify recovery.

**The default application is a working local simulation.** It includes a real React frontend,
FastAPI backend, durable SQLite records, transactional approval controls, an executable
checkout fixture, and automated tests. The investigator is deterministic. There are no
Bedrock calls or AWS connections in local mode. A separate AWS implementation is now
included: Cognito PKCE, a DynamoDB controller, durable queues, restricted Lambda
recovery, Guardrails and an AgentCore managed harness, defined with AWS CDK.
An authenticated Lambda recovery was verified in AWS on November 23: checkout-dev
returned from the failing version 9 to healthy version 8. The November 26 work adds
owned project connections, saved releases, automatic failure signals and additional
AWS connectors. A real automatic alarm, native investigation, authenticated approval
and checkout-dev recovery also passed on November 26. See the
[delivery record](docs/DELIVERY-2026-11-26.md) for the exact verification scope, and
[connect an application](docs/CONNECTING-PROJECTS.md)
for setup steps. Local tests and SDK mocks remain separate from live AWS evidence.
See [AWS setup and deployment](docs/AWS-MIGRATION.md).

## Run locally

Prerequisites: Node.js 22.12+ (tested with 26), Python 3.14, and uv.

```sh
npm ci
uv sync --frozen --extra cloud
npm run dev
```

Open **http://127.0.0.1:5187**. The API listens on **http://127.0.0.1:8187**;
interactive API documentation is at **http://127.0.0.1:8187/docs**.
Both servers bind to loopback. Use Ctrl+C to stop them.

For the production build preview, stop `npm run dev`, run `npm run dev:api`, and run
`npm run build && npm run preview` in another terminal. The preview uses port 4173
and proxies API requests to port 8187.

The local app has no login credentials. Select **Open workspace** to create an explicitly
local operator session in an HttpOnly, SameSite=Strict cookie. This is not Cognito
authentication and is intentionally unsuitable for public hosting.

## Try the workflow

1. Open the dashboard, choose **Workspace**, and describe the incident.
2. Select **Investigate incident**. Inspect the deployment, logs and approved runbook.
3. Review version 13 → 12, the expected revision, and the five-minute approval window.
4. Select **Approve rollback**. The separate executor consumes approval once, compares
   the current revision, changes the simulated alias, and executes three health checks.
5. See the resulting deployment state and complete audit record.

Sign-in opens **Dashboard**. A protected incident or project link returns to that exact
page after sign-in. Public navigation contains Overview and Evidence; signed-in
navigation contains Dashboard, Workspace and Projects. Local views are labelled as
simulation. Private operations stay behind the operator session.

## Dashboard and public evidence

Open **Dashboard** to review service connections, recorded health, pending approvals,
investigation history and outcomes. Period, project, status and search filters narrow
the view. History shows ten records per page, with expandable details and exact incident
links. **Export** downloads allowlisted JSON/CSV facts for the period and project;
history status and search filters do not change the report scope. Exports omit descriptions, logs,
operator identity or approval material. Health checks run only after **Check health**;
dashboard rendering reads stored records and never starts a model or recovery.

The dashboard shows timestamps and missing values explicitly. Reported harness tokens
are not complete AWS billing. Recovery duration is creation-to-verification time,
not full-outage MTTR. Counts are bounded to the latest 500 indexed records, with a
coverage notice when truncated. Legacy records retain unknown origin and usage.

Usage, charts and measurement notes are under **Usage and analytics**. An exhausted
allowance is explicit; existing history and recovery review remain accessible.

Open **Evidence** (`/proof`) without signing in to inspect the recorded AWS
recovery, rules, architecture, build story and competition checklist. It is a static,
redacted package. Five deployed adversarial requests passed on November 27: request
Guardrails blocked each before native harness invocation, without creating a proposal,
execution or alias change. These screening observations stay separate from the eight
simulator cases and the earlier successful native-harness recovery. This page does not
certify competition eligibility or submission. See the
[dashboard release record](docs/DASHBOARD-RELEASE-2026-11-27.md).

```sh
npm run proof:check
```

The repository includes the application, required build/test/deployment scripts and
reviewed evidence. Local maintainer settings, generated screenshots, private build
assemblies, AWS credentials, runtime databases and deployment outputs are excluded.
The running-app screenshot has one canonical copy in `public/evidence`.
`proof:prepare` deliberately regenerates static evidence from available private
records; a clean clone keeps the committed redacted package and runs `proof:check`.

The backend still supports injection, healthy and dependency-failure fixtures, expiry
and stale-deployment drills, evaluation reports and a captured replay. Automated checks
exercise those capabilities through the API. Reports remain available in `artifacts`.
Browser tests use a separate temporary database to keep test runs out of your workspace.

## Checks

```sh
npm run check
npm run format:check
npm run proof:check
npm run contracts
npm run evaluate
npx playwright install chromium
npm run test:e2e
npx playwright test --config playwright.preview.config.ts
```

Stop running development or preview servers before the browser suites; the tests
start their own servers and use temporary databases. `npm run test:preview` builds
and runs the production-preview suite as a standalone command.

Run the dedicated behavior baselines with `npm run test:characterization`. See
[Characterization tests](docs/CHARACTERIZATION.md) for the inventory, recorded cases
and explicit baseline update commands.

Python-only: `.venv/bin/python -m pytest -q`. Evaluation artifacts are in `artifacts`.
Runtime data and session hashes are stored in `.data/revertguard.sqlite3` and ignored by Git.
Restarting the API retains history and marks interrupted work for manual review.

## Local protection boundaries

- Owner-scoped incident access and strict request schemas.
- Immutable action hash; target, region, function, alias, versions and revision binding.
- Server-time expiry; idempotent retries; single-use approval consumption.
- Per-target execution lock and transactional simulated revision comparison.
- Unknown execution outcome requires review instead of an automatic second change.
- Local prompt fixtures, sensitive-value redaction, quarantined injected-log fixture.
- Origin and host validation for local requests; no tokens in browser storage.

Local prompt screening is a conservative deterministic fixture, **not** production prompt
injection protection. The eight local adversarial prompt fixtures and independent
authorization tests serve different purposes. The new cloud tests use Moto and SDK
test doubles. AWS IAM, Bedrock Guardrails, managed harness limits, DynamoDB transactions,
Cognito and real Lambda behavior require separate cloud evidence. The recorded
checkout-dev workflow establishes that target's historical acceptance; it does not
establish live acceptance for every adapter or a newly built release.

## Project documents

- [Architecture and API contracts](docs/ARCHITECTURE.md)
- [Local implementation and AWS transition](docs/IMPLEMENTATION.md)
- [AWS implementation, setup and deployment](docs/AWS-MIGRATION.md)
- [Rule enforcement and evaluation](docs/RULES.md)
- [Local verification results](docs/VERIFICATION.md)
- [Characterization test inventory and baselines](docs/CHARACTERIZATION.md)
- [References and licenses](docs/REFERENCES.md)
- [Reference implementation comparison](docs/REFERENCE-COMPARISON.md)
- [Dashboard release and competition readiness](docs/DASHBOARD-RELEASE-2026-11-27.md)
- [Competition article draft](docs/COMPETITION-DRAFT.md)

The original DESIGN.md, tokens.json, variables.css and theme.css are preserved. New
application code is MIT licensed, copyright 2026 SRI VILLIAM SAI A. Node and Python
dependencies are locked.

`uv.lock` and `package-lock.json` are intentionally versioned for reproducible installs.
They describe dependencies, versions, public download URLs and integrity hashes.
Credentials, environment files, runtime data and generated build/test output are ignored.
