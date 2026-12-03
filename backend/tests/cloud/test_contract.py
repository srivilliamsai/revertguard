import json
import re
from pathlib import Path

from fastapi.testclient import TestClient
from revertguard.export_contract import cloud_contract, cloud_contract_app


def test_cloud_contract_matches_checked_in_artifact():
    path = Path(__file__).resolve().parents[3] / "artifacts/cloud-openapi.json"
    assert cloud_contract() == json.loads(path.read_text())


def test_every_cloud_route_enforces_its_documented_access():
    app = cloud_contract_app()
    claims = {}

    @app.middleware("http")
    async def jwt_authorizer_context(request, call_next):
        request.scope["aws.event"] = {"requestContext": {"authorizer": {"jwt": {"claims": claims}}}}
        return await call_next(request)

    paths = cloud_contract()["paths"]
    assert all("/local/" not in path for path in paths)
    protected = []
    with TestClient(app) as client:
        for path, operations in paths.items():
            url = re.sub(r"\{[^}]+\}", "example", path)
            for method, operation in operations.items():
                is_public = operation["x-revertguard-access"] == "public"
                response = client.request(method.upper(), url)
                assert response.status_code == (200 if is_public else 401), (method, path)
                if not is_public:
                    assert operation["security"] == [{"CognitoAccessToken": []}]
                if operation["x-revertguard-access"] == "operator":
                    protected.append((method, url))
        claims.update(
            iss="https://issuer.example",
            client_id="test",
            token_use="access",
            sub="pending-user",
            exp=4_000_000_000,
        )
        assert client.get("/api/access-status").json()["access"] == "pending"
        for method, url in protected:
            assert client.request(method.upper(), url).status_code == 401, (method, url)
        claims["cognito:groups"] = ["operators"]
        assert client.get("/api/access-status").json()["access"] == "operator"
        assert client.get("/api/session").json()["owner"] == "pending-user"
        claims["token_use"] = "id"
        assert client.get("/api/access-status").status_code == 401
