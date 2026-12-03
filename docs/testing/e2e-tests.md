# Browser end-to-end tests

Playwright starts its own loopback servers and isolated test state. Stop any development or preview server you started before starting these tests.

```sh
npx playwright install chromium
npm run test:e2e
npm run test:preview
```

| Coverage                                       | Specifications                                                                                                   |
| ---------------------------------------------- | ---------------------------------------------------------------------------------------------------------------- |
| Sign-in and equivalent simulator workflows     | [Workflow](../../e2e/workflow.spec.ts), [registration](../../e2e/registration.spec.ts)                           |
| Project connections and approval               | [Projects](../../e2e/projects.spec.ts), [workflow](../../e2e/workflow.spec.ts)                                   |
| Recorded history and reporting                 | [Dashboard](../../e2e/dashboard.spec.ts), [compact dashboard](../../e2e/compact.spec.ts)                         |
| Keyboard, responsive layout, and accessibility | [Dropdowns](../../e2e/dropdowns.spec.ts), [mobile](../../e2e/mobile.spec.ts), [layout](../../e2e/layout.spec.ts) |
| Built frontend                                 | [Production preview](../../e2e/preview.spec.ts)                                                                  |

Hosted CI tests the candidate frontend extracted from the same release package verified by the recovery job. Browser runs exercise the local API contracts. Live AWS verification covers managed login, real policies, and provider execution.

[Test strategy](test-strategy.md) · [CI workflow](../../.github/workflows/check.yml)
