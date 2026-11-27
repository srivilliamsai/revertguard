"""Bounded public HTTPS probes with DNS/IP pinning and no redirects or credentials."""

import http.client
import ipaddress
import json
import socket
import ssl
from urllib.parse import urlsplit


class PublicHTTPSConnection(http.client.HTTPSConnection):
    def connect(self):
        addresses = socket.getaddrinfo(self.host, self.port, type=socket.SOCK_STREAM)
        if not addresses or any(
            not ipaddress.ip_address(item[4][0]).is_global for item in addresses
        ):
            raise ValueError("Health checks require a public internet address")
        self.sock = socket.create_connection((addresses[0][4][0], self.port), self.timeout)
        self.sock = self._context.wrap_socket(self.sock, server_hostname=self.host)


def matches_expected(body, expected):
    return all(
        key in body
        and json.dumps(body[key], sort_keys=True, allow_nan=False)
        == json.dumps(value, sort_keys=True, allow_nan=False)
        for key, value in expected.items()
    )


def probe_https(check, health_version):
    parts = urlsplit(check.url)
    if (
        parts.scheme != "https"
        or parts.port not in (None, 443)
        or parts.username
        or parts.password
        or parts.query
        or parts.fragment
    ):
        raise ValueError("Invalid HTTPS health URL")
    connection = PublicHTTPSConnection(
        parts.hostname, timeout=3, context=ssl.create_default_context()
    )
    try:
        connection.request(
            "GET",
            parts.path or "/",
            headers={"Accept": "application/json", "Cache-Control": "no-cache"},
        )
        response = connection.getresponse()
        data = response.read(16001)
        if len(data) > 16000 or response.status != 200:
            return False
        body = json.loads(data)
        return (
            isinstance(body, dict)
            and body.get("version") == health_version
            and matches_expected(body, check.expected)
        )
    finally:
        connection.close()
