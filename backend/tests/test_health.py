import io
from unittest.mock import MagicMock

import pytest
from revertguard.health import PublicHTTPSConnection, probe_https
from revertguard.projects import HealthCheck


@pytest.mark.parametrize(
    "addresses",
    [["127.0.0.1"], ["169.254.169.254"], ["10.0.0.1"], ["::1"], ["8.8.8.8", "192.168.1.1"]],
)
def test_probe_blocks_private_or_mixed_dns(monkeypatch, addresses):
    monkeypatch.setattr(
        "socket.getaddrinfo", lambda *a, **k: [(2, 1, 6, "", (ip, 443)) for ip in addresses]
    )
    connect = MagicMock()
    monkeypatch.setattr("socket.create_connection", connect)
    with pytest.raises(ValueError, match="public internet"):
        PublicHTTPSConnection("health.example.com").connect()
    connect.assert_not_called()


def test_probe_pins_resolved_address_and_tls_hostname(monkeypatch):
    monkeypatch.setattr("socket.getaddrinfo", lambda *a, **k: [(2, 1, 6, "", ("8.8.8.8", 443))])
    connect = MagicMock()
    monkeypatch.setattr("socket.create_connection", connect)
    connection = PublicHTTPSConnection("health.example.com", timeout=3)
    context = MagicMock()
    connection._context = context
    connection.connect()
    connect.assert_called_once_with(("8.8.8.8", 443), 3)
    context.wrap_socket.assert_called_once_with(
        connect.return_value, server_hostname="health.example.com"
    )


@pytest.mark.parametrize(
    "status,body,passed",
    [
        (200, b'{"version":"v8","healthy":true}', True),
        (200, b'{"version":"v9","healthy":true}', False),
        (302, b"{}", False),
        (200, b"x" * 16001, False),
    ],
)
def test_https_checks_bind_release_no_redirect_and_bounded_body(monkeypatch, status, body, passed):
    connection = MagicMock()
    response = connection.getresponse.return_value
    response.status = status
    response.read.side_effect = io.BytesIO(body).read
    monkeypatch.setattr("revertguard.health.PublicHTTPSConnection", lambda *a, **k: connection)
    check = HealthCheck(
        name="business",
        transport="https",
        url="https://app.example.com/health",
        expected={"healthy": True},
    )
    assert probe_https(check, "v8") is passed
    connection.close.assert_called_once()
    assert connection.request.call_args.args[:2] == ("GET", "/health")
