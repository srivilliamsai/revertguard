import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from .api import create_app


def cloud_contract_app():
    from .cloud.api import create_cloud_app

    # Contract generation must work in CI without AWS clients, credentials or tables.
    settings = SimpleNamespace(run_limit=10, issuer="https://issuer.example", client_id="test")
    return create_cloud_app(
        settings,
        service=SimpleNamespace(store=object(), clock=lambda: 0),
        projects=SimpleNamespace(mode="cloud"),
    )


def cloud_contract():
    from fastapi.routing import APIRoute

    app = cloud_contract_app()
    schema = app.openapi()
    schema["components"]["securitySchemes"] = {
        "CognitoAccessToken": {
            "type": "http",
            "scheme": "bearer",
            "bearerFormat": "JWT",
            "description": "Cognito access token verified by API Gateway for this browser client.",
        },
    }
    for route in app.routes:
        if not isinstance(route, APIRoute):
            continue
        if any(dep.call.__name__ == "operator" for dep in route.dependant.dependencies):
            access = "operator"
        elif route.path == "/api/access-status":
            access = "authenticated"
        elif route.path in {"/api/health", "/api/registration-status"}:
            access = "public"
        else:
            raise ValueError(f"Unclassified AWS API route: {route.path}")
        for method in route.methods:
            operation = schema["paths"][route.path][method.lower()]
            operation["x-revertguard-access"] = access
            if access != "public":
                operation["security"] = [{"CognitoAccessToken": []}]
                operation["responses"]["401"] = {
                    "description": "Sign-in or operator access is required."
                }
    return schema


def export() -> None:
    root = Path(__file__).resolve().parents[2]
    with TemporaryDirectory(prefix="revertguard-schema-") as directory:
        schema = create_app(f"{directory}/schema.sqlite3", step_delay=0).openapi()
    (root / "artifacts").mkdir(exist_ok=True)
    (root / "artifacts/openapi.json").write_text(json.dumps(schema, indent=2) + "\n")
    (root / "artifacts/cloud-openapi.json").write_text(
        json.dumps(cloud_contract(), indent=2) + "\n"
    )


if __name__ == "__main__":
    export()
