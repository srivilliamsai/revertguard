from concurrent.futures import ThreadPoolExecutor
from threading import Lock
from unittest.mock import Mock

import boto3
import pytest
from fastapi.testclient import TestClient
from revertguard.cloud.api import create_cloud_app

from infra.registration.trigger import FULL, registration

from .test_boundaries import settings


class MissingUser(Exception):
    pass


@pytest.fixture
def signup(aws_store):
    table = boto3.resource("dynamodb").Table("revertguard-test")
    directory = Mock()
    directory.exceptions.UserNotFoundException = MissingUser
    directory.admin_get_user.side_effect = MissingUser

    def invoke(email, source="PreSignUp_SignUp", sub="example-sub"):
        event = {
            "triggerSource": source,
            "userPoolId": "pool",
            "userName": email,
            "request": {"userAttributes": {"email": email, "sub": sub}},
            "response": {},
        }
        return registration(event, table, directory)

    return invoke, table, directory


def test_lifetime_registration_limit_and_retries(signup):
    invoke, table, directory = signup
    directory.admin_get_user.side_effect = None
    with pytest.raises(ValueError, match="existing account"):
        invoke("existing@example.org")
    directory.admin_get_user.side_effect = MissingUser
    invoke("one@example.org")
    invoke("one@example.org")
    for i in range(2, 6):
        invoke(f"user{i}@example.org")
    with pytest.raises(ValueError, match=FULL):
        invoke("six@example.org")
    for _ in range(2):
        invoke("one@example.org", "PostConfirmation_ConfirmSignUp")
        invoke("one@example.org", "PostConfirmation_ConfirmForgotPassword")
    with pytest.raises(ValueError, match=FULL):
        invoke("one@example.org")
    with pytest.raises(ValueError, match=FULL):
        invoke("admin@example.org", "PreSignUp_AdminCreateUser")
    assert table.get_item(Key={"pk": "SIGNUPS#pool"})["Item"]["used"] == 5


def test_two_requests_for_last_place(signup):
    invoke, table, _ = signup
    for i in range(4):
        invoke(f"user{i}@example.org")
    # DynamoDB serializes each conditional write on one item. Moto's in-process
    # table is not thread-safe, so serialize only the emulated update operation.
    atomic = Lock()
    update = table.update_item

    def atomic_update(**kwargs):
        with atomic:
            return update(**kwargs)

    table.update_item = atomic_update

    def attempt(email):
        try:
            invoke(email)
            return True
        except ValueError as exc:
            assert str(exc) == FULL
            return False

    with ThreadPoolExecutor(2) as workers:
        assert sorted(workers.map(attempt, ["a@example.org", "b@example.org"])) == [False, True]


def test_pending_identity_can_only_read_access_status():
    config = settings()
    service = Mock()
    app = create_cloud_app(config, service=service)
    claims = {
        "iss": config.issuer,
        "client_id": config.client_id,
        "token_use": "access",
        "sub": "applicant",
        "exp": 4000000000,
    }

    @app.middleware("http")
    async def gateway(request, call_next):
        request.scope["aws.event"] = {"requestContext": {"authorizer": {"jwt": {"claims": claims}}}}
        return await call_next(request)

    with TestClient(app) as client:
        assert client.get("/api/access-status").json() == {
            "access": "pending",
            "owner": "applicant",
        }
        for path in ["session", "targets", "stats", "incidents"]:
            assert client.get("/api/" + path).status_code == 401
        assert (
            client.post("/api/incidents", json={"description": "example incident"}).status_code
            == 401
        )
        decision = client.post(
            "/api/incidents/example/decision",
            headers={"idempotency-key": "pending-user-decision"},
            json={"decision": "approve", "action_hash": "0" * 64},
        )
        assert decision.status_code == 401
        claims["cognito:groups"] = ["operators"]
        assert client.get("/api/access-status").json()["access"] == "operator"
        assert client.get("/api/session").status_code == 200
        claims["token_use"] = "id"
        assert client.get("/api/access-status").status_code == 401
    assert service.mock_calls == []
