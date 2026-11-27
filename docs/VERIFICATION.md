# Verification record — November 27, 2026

The default application is a deterministic local simulation. Cloud observations are
labelled separately. Source and hosted checks are available at
[srivilliamsai/revertguard](https://github.com/srivilliamsai/revertguard) and its
[Actions page](https://github.com/srivilliamsai/revertguard/actions).

## Local checks

| Command | Observed result |
| --- | --- |
| `npm run check` | 41 frontend and 275 backend tests; TypeScript, Ruff and production build passed. |
| `npm run format:check` | Passed. Python formatting also passed. |
| `npm run evaluate` | 8/8 deterministic simulator cases. `cloud_verified` is false. |
| `npm run test:e2e` | 27 browser tests passed, including owner boundaries, mobile and accessibility. |
| `npm run test:preview` | 2 production-preview workflow tests passed. |
| `npm run cloud:build` | Locked Linux ARM64 packaging passed. |
| `npm run cloud:check` | 30 offline infrastructure assertions passed, including direct public evidence routing and API/asset isolation. |
| `npm run cloud:synth` | Strict synthesis passed without AWS credentials or lookups. |
| `npm run proof:check` | Static evidence, labels, observations and redaction checks passed. |

The later source-link change also passed frontend tests, types, build and the focused
public-evidence browser/accessibility test. Hosted CI runs the full checks from the
published source; its actual result is reported by GitHub Actions rather than inferred
from local results. The original four root design files remain unchanged.

## Recorded AWS acceptance

The November 26 checkout-dev workflow used a real CloudWatch signal, native managed
harness investigation, authenticated approval and a v9-to-v8 rollback. An expired
first proposal stayed unexecuted. Immediate verification initially observed the old
version; read-only reconciliation later confirmed v8 and three required checks
without a second dispatch. See the [delivery record](DELIVERY-2026-11-26.md).

The November 27 dashboard update reached `UPDATE_COMPLETE`; its template and seven
backend code digests matched the reviewed assets. The native harness remained ready,
the API role's trust/boundary/policy and physical resources were preserved, and the
checkout alias revision stayed unchanged. Dashboard filters, JSON/CSV downloads and
an explicit healthy-v8 check passed. Anonymous dashboard access returned 401.

Five fresh adversarial requests were submitted through the authenticated app. Request
Guardrails blocked all five before native harness invocation. No proposal, execution
or alias revision change occurred. These are deployed request-screening observations,
not five native-model refusals or an exhaustive live IAM audit. Public observations
are in [the static manifest](../public/evidence/manifest.json) and the
[release record](DASHBOARD-RELEASE-2026-11-27.md).

## Repository contents

`uv.lock` and `package-lock.json` are intentional source files for reproducible
dependency resolution. The reviewed Python lock contains 71 packages and 527 public
PyPI URLs, without credential, authenticated-URL or personal-path findings. This is a
file-content check, not a claim that every dependency is free of vulnerabilities.

Environment secrets, AWS/SSH configuration, private keys, runtime databases, caches,
build output, generated screenshots and private cloud evidence are ignored. The
public running-app image has a single canonical copy in `public/evidence`. Local
maintainer instructions, superseded operational notes and the publication helper are
excluded from the public source; necessary app, test and deployment scripts remain.

Other real applications were not supplied. ECS, CodeDeploy and static website
adapters have local/browser and SDK-contract evidence; their live acceptance is not
claimed. Entrant eligibility, originality and final competition submission remain
owner confirmations.
