# API examples

## Local simulator example

Start the [local app](../DEVELOPMENT.md#install-and-run), then run the following from a shell. This example creates an isolated cookie file and starts one simulated investigation.

```sh
umask 077
revertguard_cookies="$(mktemp)"
trap 'rm -f "$revertguard_cookies"' EXIT
revertguard_api="http://127.0.0.1:5187"

curl -fsS -c "$revertguard_cookies" -X POST "$revertguard_api/api/local/session"
curl -fsS -b "$revertguard_cookies" -X POST "$revertguard_api/api/incidents" \
  -H 'Content-Type: application/json' \
  --data '{"target_id":"checkout-dev","description":"Checkout started returning HTTP 500 after a deployment.","scenario":"regression"}'
```

Read `GET /api/incidents/{incident_id}` using the returned ID and the same cookie file. In Dashboard or Workspace, inspect the evidence and proposal before practicing a decision. See the [decision contract](approval-api.md) for required fields and replay behavior.

## AWS read-only requests

```http
GET /api/health HTTP/1.1
Host: your-reviewed-revertguard-origin
```

After authenticating through the app's approved Cognito flow, an authorized API client can check its access state.

```http
GET /api/access-status HTTP/1.1
Host: your-reviewed-revertguard-origin
Authorization: Bearer <access-token>
```

Handle tokens through the authorized client session. Keep authentication artifacts outside logs and the repository.

[Authentication](authentication.md) · [OpenAPI schemas](openapi.md)
