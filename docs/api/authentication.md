# API authentication

## AWS sessions

The app uses Cognito managed login with the OAuth authorization code flow and PKCE. Its browser session and OAuth state are stored per tab. Keep the sign-in and callback in the same tab. The callback consumes state once and returns to a validated same-origin `/app` path, with Dashboard as the default.

| Route or request                       | Access                                                                    |
| -------------------------------------- | ------------------------------------------------------------------------- |
| `GET /api/health`                      | Public service and revision information                                   |
| `GET /api/registration-status`         | Public registration availability                                          |
| `GET /api/access-status`               | Valid Cognito access token. Returns the owner and `pending` or `operator` |
| `GET /api/session` and operator routes | Valid access token for an approved member of `operators`                  |

Send `Authorization: Bearer <access-token>` on protected AWS API requests. API Gateway validates the token. The application checks the issuer, client ID, access token type, expiry, and subject from the verified Gateway claims. The subject supplies record ownership. A verified account awaiting approval can read its access status.

The owner adds approved accounts to `operators` after verifying the account. Sign in again to obtain updated group claims. The browser clears expired local session data and signs in through Cognito again.

## Simulator sessions

`POST /api/local/session` starts an HttpOnly, same-site local session. Use its cookie with local protected routes. `GET /api/session` reads the session, and `DELETE /api/session` signs out. The local setup is intended for loopback.

[Browser authentication](../../web/cloudAuth.ts) · [Cloud API checks](../../backend/revertguard/cloud/api.py) · [Account setup](../USER-MANUAL.md#1-sign-in)
