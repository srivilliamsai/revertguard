# Characterization tests

The baselines record the current simplified RevertGuard UI after the scroll-overlap fix
on 22 November 2026. They capture observable behavior so a future refactor produces a
reviewable difference when that behavior changes.

The previous tests already checked workflows, authorization and regressions. Some of
those assertions characterize behavior, but there was no dedicated recorded baseline
suite. Those existing tests are retained.

| Test file | Role |
| --- | --- |
| `backend/tests/test_service.py` | Domain, approval, concurrency and security regression tests |
| `backend/tests/test_api.py` | HTTP workflow and security integration tests |
| `web/api.test.ts` | Client request and error-handling unit tests |
| `e2e/workflow.spec.ts` | Complete browser workflows and accessibility |
| `e2e/mobile.spec.ts` | Responsive layout, touch controls and mobile recovery |
| `e2e/layout.spec.ts` | Regression test for the reported scrolling overlap |
| `backend/tests/test_characterization.py` | 11 recorded API response cases |
| `web/App.characterization.test.tsx` | 18 UI and outgoing-request baseline cases |
| `web/session.regression.test.tsx` | 5 session-expiry, re-entry and delayed-response regressions |
| `backend/tests/test_review_regressions.py` | 6 statistics, ownership and preview-origin regressions |
| `e2e/preview.spec.ts` | Built-preview session restoration and complete recovery |

The API cases cover regression, injected logs, healthy and dependency scenarios;
approval, rejection, expiry, stale state and repeated decisions; session behavior; and
validation errors. They use the real FastAPI application, SQLite store, investigator
and executable recovery fixture in temporary storage. Only the clock and generated
UUIDs are controlled. Session cookie values are excluded from the recordings.

The UI cases render the actual App in jsdom and replay those recorded HTTP responses.
They capture headings, text, form values and constraints, enabled actions, status and
error messages, proposal details and evidence expansion. They also record submission,
approval and rejection requests, stale-state handling and preservation of input after
a network failure. CSS class names, React internals and localized audit times are
excluded. The browser suite independently checks layout, scrolling and accessibility.

API recordings live in `backend/tests/baselines`. UI snapshots live in
`web/__snapshots__/App.characterization.test.tsx.snap`. Both are repository files.
The standard CI checks run these cases automatically through `npm run check`.

Run just the characterization suite without updating its baselines:

```sh
npm run test:characterization
```

Run the complete local verification:

```sh
npm run check
npm run format:check
npm run test:e2e
npx playwright test --config playwright.preview.config.ts
```

Stop a running `npm run dev` before the browser tests; they start their own server on
ports 5187 and 8187. The built-preview suite uses ports 4173 and 8187 and starts its
own API with a separate temporary database. The characterization suite runs in process.

The review fixes have dedicated regressions alongside the recorded baselines. They
cover expired authentication on reads and submissions, fresh sign-in from the overview,
and older responses arriving after a replacement session. Statistics are tested with
more than 100 incidents, multiple owners and stale or expired pending proposals.
Production preview is checked through both allowed localhost origins and the actual
built browser application. Existing characterization recordings remain unchanged.

After an intentional behavior change, explicitly recapture and review the differences:

```sh
.venv/bin/python -m pytest backend/tests/test_characterization.py --update-characterization
npm run test:characterization:web -- --update
npm run test:characterization
```

Review the JSON and snapshot changes before accepting a new baseline. An unexpected
failure should be investigated before using an update command.

A controlled drift check changed a recorded successful recovery from three health
checks to two. The API comparison and UI snapshot comparison both failed as expected.
The original fixture was then restored byte for byte and the suites were rerun.

One existing API detail is recorded explicitly: repeating an accepted decision with
the same idempotency key returns the current incident with an empty `events` list;
a subsequent incident GET returns the complete audit history. The frontend already
uses that GET after a decision. This baseline records the existing response contract.

All recordings describe the deterministic local simulator. AWS authorization, model
behavior and real Lambda changes require separate cloud tests.
