import pytest
from revertguard.investigator import redact


@pytest.mark.parametrize(
    "prefix",
    [
        "Authorization: Bearer ",
        "Cookie: ",
        '"access_token": "',
        '"aws_session_token": "',
        "password=",
    ],
)
def test_credentials_are_withheld_before_logs_or_requests_reach_model_or_ui(prefix):
    assert "private-value" not in redact(prefix + "private-value\nValueError: pricing missing")
    assert "ValueError: pricing missing" in redact(
        prefix + "private-value\nValueError: pricing missing"
    )


def test_standalone_jwt_is_withheld():
    token = "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiJvcGVyYXRvciJ9.c2lnbmF0dXJl"
    assert token not in redact("Request supplied " + token)
