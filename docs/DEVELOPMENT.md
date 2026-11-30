# Development guide

## Install and run

Requirements: Node.js 22.12 or later, Python 3.14 and uv.

```sh
npm ci
uv sync --frozen --extra cloud
npm run dev
```

The frontend uses `http://127.0.0.1:5187`; the API uses
`http://127.0.0.1:8187`. API documentation is available at
`http://127.0.0.1:8187/docs`. Both servers bind to loopback. Stop them with Ctrl+C.

The development application is a deterministic simulator. It does not connect to
AWS or invoke Bedrock. **Open dashboard** creates a local operator session;
**Workspace** contains the investigation form. Cloud authentication and deployment
use the separate [AWS setup guide](AWS-MIGRATION.md).

Runtime state is stored in the ignored `.data/revertguard.sqlite3` database.
Restarting the API retains incident history and marks interrupted work for review.

## Project layout

| Directory                   | Purpose                                                          |
| --------------------------- | ---------------------------------------------------------------- |
| `web`                       | React/TypeScript interface and client tests                      |
| `backend/revertguard`       | FastAPI, domain rules, persistence and simulator                 |
| `backend/revertguard/cloud` | AWS adapters and native managed-harness integration              |
| `backend/tests`             | API, domain, adapter and authorization tests                     |
| `infra`                     | CDK resources, connection policies and infrastructure assertions |
| `e2e`                       | Playwright workflows, responsive layout and accessibility checks |
| `public`                    | Static assets, public evidence and third-party asset licenses    |

Keep the original `DESIGN.md`, `tokens.json`, `variables.css` and `theme.css` as the
visual sources. Normalize their tokens in the frontend adapter.

## Check changes

```sh
npm run check
npm run format:check
npm run proof:check
npx playwright install chromium
npm run test:e2e
npm run test:preview
```

`check` runs TypeScript, frontend tests, Python lint/tests and the production build.
The browser suites start their own servers and temporary databases. Stop development
or preview servers before running them. The preview suite uses ports 4173 and 8187.

| Command                    | What it checks                                                                               |
| -------------------------- | -------------------------------------------------------------------------------------------- |
| `npm run lint`             | TypeScript types and Python lint rules, including bugbear checks                             |
| `npm run test:api:core`    | Core backend tests, including the simulator and provider adapter tests                       |
| `npm run test:recovery`    | All cloud regression tests and CDK assertions for locks, alerts and State backup             |
| `npm run review:files`     | Indexed files against `.gitignore` and explicit confidential labels. Reports filenames only. |
| `npm run review:workflows` | GitHub Actions configuration with the pinned actionlint CLI                                  |
| `npm run review`           | File, workflow, lint, formatting and public evidence checks together                         |
| `npm run audit:javascript` | npm lockfile advisories, with a failing exit status at high severity or above                |
| `npm run audit:python`     | Advisories for the Python environment installed with `uv sync --frozen --extra cloud`        |

Run the file check after staging a proposed commit. The workflow check uses Go 1.25 or
later and downloads the pinned actionlint version on first use. GitHub Actions runs both
checks on pushes and pull requests.

## GitHub checks

`Local verification` runs Application and API, Recovery conformance, and Browser in
parallel on GitHub-hosted runners. The `local` check passes when all three jobs succeed.
CI splits the backend tests between the core and cloud suites and uses Python 3.14.4.

CodeQL scans Python, JavaScript/TypeScript, and GitHub Actions on pull requests to
`main`, pushes to `main`, and weekly. Supply-chain reports run on `main` and weekly.
Review Scorecard and CodeQL findings in GitHub code scanning and dependency advisories
in the audit job logs. Supply-chain findings are advisory for the functional CI check.

For infrastructure changes:

```sh
npm run cloud:build
npm run cloud:check
npm run cloud:synth
```

These commands package Linux ARM64 dependencies, check infrastructure boundaries and
synthesize with a placeholder account and AWS lookups disabled. They do not deploy
resources or invoke models. Account-bound synthesis and deployment are documented in
[AWS setup](AWS-MIGRATION.md) and [Connecting projects](CONNECTING-PROJECTS.md).

## API contracts and behavior baselines

Regenerate the API schema and TypeScript contract after an intentional API change:

```sh
npm run contracts
```

Keep `artifacts/openapi.json` and `web/generated/schema.d.ts` synchronized with the
backend. CI regenerates them and rejects uncommitted contract changes.

Recorded response fixtures live in `backend/tests/baselines`; UI snapshots live in
`web/__snapshots__`. These committed fixtures define observable API and UI behavior.
Run their checks with:

```sh
npm run test:characterization
```

After an intentional behavior change, update the baselines and review the diff:

```sh
.venv/bin/python -m pytest backend/tests/test_characterization.py --update-characterization
npm run test:characterization:web -- --update
```

Do not update a baseline solely to dismiss an unexplained failure. Session cookie
values and credentials must stay outside recorded fixtures.

## Generated output

`npm run evaluate` generates deterministic simulator evaluation and replay files in
`artifacts`. The development-only `/api/proof` and `/api/replay` endpoints return
these files when present. Their output is ignored by Git and does not establish
live AWS behavior.

The app's public Evidence page uses the committed, redacted package under
`public/evidence` and `web/evidence.generated.json`. `npm run proof:check` validates
that package without private inputs. `npm run proof:prepare` is a maintainer command
that rebuilds it from available private records; review any resulting changes before
publication.

Keep runtime databases, credentials, account-specific connection plans, cloud build
assemblies, assistant settings, task plans and generated reports out of commits.
`uv.lock`, `package-lock.json`, API contracts, test fixtures and asset licenses are
intentional repository files.
