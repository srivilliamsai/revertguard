# RevertGuard development

The default app is the complete local simulator. Cloud adapters and CDK resources
are developed and verified locally before deployment. Do not deploy, invoke paid models,
or connect real accounts unless the user requests the cloud stage.
AWS login is user-controlled; do not read or log tokens or ask for access keys in chat.
Deployment and paid model verification require a configured deployment identity and
review of the concrete synthesized infrastructure and diff.

## Architecture

- React/TypeScript frontend in `web`; FastAPI/Python service in `backend/revertguard`.
- SQLite is the local approval, audit and deployment adapter. AWS code lives separately
  in backend/revertguard/cloud; infrastructure lives in infra.
- The local agent is deterministic and must be labelled as a simulation. Cloud mode
  uses the native AgentCore managed harness with fixed tools and fail-closed hooks.
- The agent recommends. The authenticated controller and executor enforce authorization.
- Never replace authoritative approval, ownership, expiry or revision checks with prompts.
- Preserve the four original root design files. Normalize tokens in a frontend adapter.

## Skills

Use project-local frontend-design and react-best-practices while keeping DESIGN.md as
the visual source. Use ECC api-design, python-patterns, python-testing, security-review,
e2e-testing, eval-harness and verification-loop when relevant. AWS skills are installed
for the future cloud stage; their presence is not authorization to access AWS.
Pinned sources are recorded in docs/skills-sources.json. Do not copy ECC global config
or enable additional hook commands as a project bootstrap side effect.

## Verification

- `npm run check`: frontend type/build/unit checks and backend lint/tests.
- `npm run evaluate`: regenerate honest local evaluation and replay artifacts.
- `npm run test:e2e`: browser workflow, boundary, mobile and accessibility tests.
- `npm run cloud:build`, `npm run cloud:check`, `npm run cloud:synth`: local ARM64
  packaging, infrastructure boundary assertions and strict offline synthesis.
- Use the workspace virtualenv directly for checks; do not require access to uv caches.
- Do not log cookies or tokens. Render evidence as text. Never claim cloud tests passed
  based on simulator results. Cloud approval and IAM tests remain a separate gate.
