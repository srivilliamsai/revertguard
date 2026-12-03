# Test strategy

| Tier                                  | Command                                       | Coverage                                                                                       |
| ------------------------------------- | --------------------------------------------- | ---------------------------------------------------------------------------------------------- |
| Application and core                  | `npm run check`                               | TypeScript, frontend behavior, Python lint and tests, and the production build                 |
| Cloud conformance                     | `npm run test:recovery`                       | SDK-boundary regressions, claims and locks, cloud authentication and reporting, and CDK checks |
| Browser                               | `npm run test:e2e` and `npm run test:preview` | Simulator workflows, built frontend, mobile layouts, and accessibility                         |
| Public proof and simulator evaluation | `npm run proof:check` and `npm run evaluate`  | Redacted evidence integrity and deterministic workflow results                                 |
| Hosted security and supply chain      | GitHub CodeQL and supply-chain workflows      | Python, JavaScript/TypeScript, workflow analysis, Scorecard, and dependency advisories         |
| AWS acceptance                        | [Live validation](aws-live-validation.md)     | Reviewed release identity, authentication, provider behavior, and observed recovery            |

Use the smallest relevant suite during development and the required hosted checks for review. The GitHub `local` check aggregates Application and API, Recovery conformance, and Browser. On eligible release refs, the release workflow attests the packaged bytes after functional and dependency checks pass.

[Integration tests](integration-tests.md) · [Browser end-to-end tests](e2e-tests.md) ·
[Development commands](../DEVELOPMENT.md#check-changes) · [Functional workflow](../../.github/workflows/check.yml)
