# OpenAPI contracts

| Mode            | Checked-in schema                                   | Runtime                                                                                                 |
| --------------- | --------------------------------------------------- | ------------------------------------------------------------------------------------------------------- |
| Local simulator | [Local OpenAPI](../../artifacts/openapi.json)       | FastAPI on loopback. Interactive docs are at `http://127.0.0.1:8187/docs` when the local API is running |
| AWS             | [Cloud OpenAPI](../../artifacts/cloud-openapi.json) | API Gateway with Cognito JWT authorization and the FastAPI Lambda adapter                               |

The cloud schema declares `CognitoAccessToken` on the applicable operations. Use the operation-level security declaration and the [authentication guide](authentication.md) when generating a client. The cloud adapter disables interactive OpenAPI routes. Runtime domain errors can be more specific than generated validation responses.

The shared [Pydantic models](../../backend/revertguard/models.py) define incidents, deployment state, decisions, and execution results. The additional project and reporting endpoints extend the schema with their own models.

After an intentional contract change, run `npm run contracts`. CI checks both JSON contracts and the generated TypeScript definitions for drift.

## Simulator controls

These routes exercise the local development fixture and replay data.

| Method and route                                 | Purpose                                                              |
| ------------------------------------------------ | -------------------------------------------------------------------- |
| `POST /api/local/deployment/advance`             | Advance the simulated deployment to exercise stale-proposal handling |
| `POST /api/local/incidents/{incident_id}/expire` | Mark a local incident's approval as expired for a workflow exercise  |
| `GET /api/proof`                                 | Read the simulator evaluation output                                 |
| `GET /api/replay`                                | Read the recorded simulator replay                                   |

[Contract exporter](../../backend/revertguard/export_contract.py) · [Development guide](../DEVELOPMENT.md)
