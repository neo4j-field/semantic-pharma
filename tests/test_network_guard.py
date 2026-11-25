"""The pytest-socket options in pyproject keep every test on the loopback host.

192.0.2.1 is in TEST-NET-1 (RFC 5737), which is never routed. If the guard is
ever lost, these tests fail on a timeout and still send nothing to a real host.
"""

from __future__ import annotations

import socket

import httpx
import pytest
from pytest_socket import SocketConnectBlockedError

OUTSIDE_HOST = "192.0.2.1"
# pytest-socket warns on every connect it refuses. Here the refusal is expected.
EXPECTED_REFUSAL = pytest.mark.filterwarnings("ignore:A test tried to use socket")


@EXPECTED_REFUSAL
def test_connect_to_an_outside_address_is_refused() -> None:
    with socket.socket() as sock:
        sock.settimeout(1.0)
        with pytest.raises(SocketConnectBlockedError, match=OUTSIDE_HOST):
            sock.connect((OUTSIDE_HOST, 443))


def test_loopback_connect_still_works() -> None:
    with socket.socket() as server:
        server.bind(("127.0.0.1", 0))
        server.listen(1)
        port = server.getsockname()[1]
        with socket.create_connection(("localhost", port), timeout=1.0) as client:
            client.sendall(b"ok")
            conn, _ = server.accept()
            with conn:
                assert conn.recv(2) == b"ok"


@EXPECTED_REFUSAL
def test_httpx_request_to_an_outside_address_is_refused() -> None:
    # trust_env=False keeps a proxy variable from sending the request elsewhere.
    with (
        httpx.Client(timeout=1.0, trust_env=False) as client,
        pytest.raises(SocketConnectBlockedError, match=OUTSIDE_HOST),
    ):
        client.get(f"https://{OUTSIDE_HOST}/")
