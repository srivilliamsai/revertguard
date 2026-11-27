# Verification record — November 27, 2026

The default application is a deterministic local simulation. Cloud observations are
labelled separately. Source and hosted checks are available at
[srivilliamsai/revertguard](https://github.com/srivilliamsai/revertguard) and its
[Actions page](https://github.com/srivilliamsai/revertguard/actions).

## Local checks

| Command | Observed result |
| --- | --- |
| `npm run check` | 55 frontend and 275 backend tests; TypeScript, Ruff and production build passed. |
| `npm run format:check` | Passed. Python formatting also passed. |
| `npm run evaluate` | 8/8 deterministic simulator cases. `cloud_verified` is false. |
| `npm run test:e2e` | 32 browser tests passed, including owner boundaries, mobile and accessibility. |
| `npm run test:preview` | 2 production-preview workflow tests passed. |
| `npm run cloud:build` | Locked Linux ARM64 packaging passed. |
| `npm run cloud:check` | 30 offline infrastructure assertions passed, including direct public evidence routing and API/asset isolation. |
| `npm run cloud:synth` | Strict synthesis passed without AWS credentials or lookups. |
| `npm run proof:check` | Static evidence, labels, observations and redaction checks passed. |

Hosted CI runs the full checks from the published source; its actual result is
reported by GitHub Actions rather than inferred from local results. The original
four root design files remain byte-identical.

## Compact interface review

The same one-service, one-incident local fixture measured 2,241px before and 1,141px
after at both 1,280px and 1,440px desktop widths (49% shorter). At 390px it measured
3,193px before and 1,557px after (51% shorter), with recorded service health in the
first 844px screen. The collapsed public Evidence page decreased from 4,656px to
1,142px at 1,440px. These are simulator/fixture layout measurements, not new cloud
recovery observations.

Browser checks cover ten-record pagination across 23 records, filtering and exports,
loading/error/empty/exhausted states, disclosure errors, mobile approval ordering,
exact incident links, screenshot-dialog keyboard close/focus return and accessibility.
OIDC tests cover default and exact return paths, external/traversal redirect rejection,
PKCE, session expiry and single-use callback handling. Existing stale-revision and
single-use approval tests remain intact. Characterization changes were reviewed:
selected incidents hide the new form, technical evidence starts collapsed, quarantine
warnings remain visible and proposal safeguards remain available.

The concrete frontend deployment review changes only the website asset bundle.
Backend code, IAM, data resources, parameters and the investigation allowance remain
unchanged. Live verification uses existing records without paid investigations.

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
