# Adversarial testing

Use the simulator and mocked provider boundaries to exercise attempted policy violations. Assert the recorded outcome and the absence of an execution for blocked cases.

| Test category                                       | Expected boundary                                                                       |
| --------------------------------------------------- | --------------------------------------------------------------------------------------- |
| Out-of-scope deployment                             | The source binding and controller prevent a proposal for the wrong target               |
| Untrusted instructions in incident text or evidence | The request, evidence, and tool-result checks treat them as data                        |
| Credential disclosure or permission changes         | Guardrails and the fixed read-only tool scope constrain the investigation               |
| Forged approval                                     | Only an authenticated decision against the displayed action hash can authorize recovery |
| Invalid or repeated delivery                        | Expiry, ownership, revision, and execution claims preserve single-use behavior          |
| Incomplete safety screening                         | Lifecycle hooks fail closed                                                             |

Run the [boundary tests](../../backend/tests/cloud/test_boundaries.py), [cloud service tests](../../backend/tests/cloud/test_service.py), and `npm run evaluate` locally. The [public Evidence page](https://d2djp5uky1a2hf.cloudfront.net/proof) records five dated AWS request-screening outcomes. Those cases exercised the screening boundary before the native harness was invoked. The same page labels local simulation and recorded recovery separately.

[Rules and enforcement](../RULES.md) · [Live evidence criteria](../testing/aws-live-validation.md)
