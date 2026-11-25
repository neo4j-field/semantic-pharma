"""Replay helpers shared by the Fabric transport and item tests.

``replay`` builds ``FabricClient`` objects over ``ReplayTransport`` with a
``FakeTime`` for every sleep and clock read, and checks on exit that each
client used every response it was given. ``fx`` and ``error_fx`` load a
recorded Fabric fixture with its response changed.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any

from pharma_load.azure_auth import AzureAuth
from pharma_load.fabric_api import FabricClient, Pacing

from ..azure_replay import Fixture, ReplayTransport, StaticCredential, load_fixture

BASE = "https://api.fabric.microsoft.com/v1"
WS = "11111111-1111-4111-8111-111111111111"
WS2 = "11111111-1111-4111-8111-222222222222"
LH = "33333333-3333-4333-8333-333333333333"
OP_URL = f"{BASE}/operations/55555555-5555-4555-8555-555555555555"
Make = Callable[..., tuple[FabricClient, ReplayTransport, "FakeTime"]]


class FakeTime:
    def __init__(self) -> None:
        self.now = 0.0
        self.sleeps: list[float] = []

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds

    def clock(self) -> float:
        return self.now


def fx(
    name: str,
    *,
    body: object = "keep",
    status: int | None = None,
    headers: dict[str, str] | None = None,
    drop: tuple[str, ...] = (),
) -> Fixture:
    """A fixture file with its response body, status or headers changed."""
    data = load_fixture("fabric", name).model_dump(mode="json")
    response = data["response"]
    if body != "keep":
        response["body"] = body
    if status is not None:
        response["status"] = status
    response["headers"].update(headers or {})
    for header in drop:
        del response["headers"][header]
    return Fixture.model_validate(data)


def error_fx(name: str, status: int, code: str) -> Fixture:
    return fx(name, status=status, body={"errorCode": code, "message": "no"})


@contextmanager
def replay() -> Iterator[Make]:
    """Build clients over replay transports, and check each used every response."""
    transports: list[ReplayTransport] = []

    def build(
        *fixtures: Fixture | str,
        retry_total: int = 0,
        poll_timeout_s: float = 1800.0,
        unused_ok: bool = False,
    ) -> tuple[FabricClient, ReplayTransport, FakeTime]:
        loaded = [fx(f) if isinstance(f, str) else f for f in fixtures]
        transport = ReplayTransport(loaded)
        if not unused_ok:
            transports.append(transport)
        time = FakeTime()
        auth = AzureAuth(credential=StaticCredential(), transport=transport)
        pacing = Pacing(time.sleep, time.clock, retry_total, poll_timeout_s)
        return FabricClient(auth, pacing), transport, time

    yield build
    for transport in transports:
        transport.assert_all_used()


def sent(transport: ReplayTransport) -> list[str]:
    return [f"{r.method} {r.url}" for r in transport.received]


def body(transport: ReplayTransport, index: int) -> Any:  # noqa: ANN401
    raw = transport.received[index].body
    assert raw is not None
    return json.loads(raw)
