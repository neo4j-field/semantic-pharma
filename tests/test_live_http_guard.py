"""The autouse guard in conftest.py stops every socket request in tests.

Each request goes to the local discard port, so a missing guard fails the test
with a refused connection and sends nothing off the machine.
"""

from __future__ import annotations

import asyncio

import httpx2
import pytest

URL = "http://127.0.0.1:9/"
GUARD = ("LiveClientInTests", "live HTTP in tests")


def _guard(caught: pytest.ExceptionInfo[BaseException]) -> tuple[str, str]:
    return type(caught.value).__name__, str(caught.value)


def test_a_plain_client_request_raises_the_live_guard() -> None:
    with httpx2.Client() as client, pytest.raises(BaseException) as caught:
        client.get(URL)
    assert _guard(caught) == GUARD


def test_an_async_client_request_raises_the_live_guard() -> None:
    async def send() -> None:
        async with httpx2.AsyncClient() as client:
            await client.get(URL)

    with pytest.raises(BaseException) as caught:
        asyncio.run(send())
    assert _guard(caught) == GUARD


def test_a_mock_transport_client_still_works() -> None:
    def serve(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(200, text=f"served {request.url.path}")

    with httpx2.Client(transport=httpx2.MockTransport(serve)) as client:
        reply = client.get(URL)
    assert (reply.status_code, reply.text) == (200, "served /")
