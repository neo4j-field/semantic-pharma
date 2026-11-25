"""Keep every test away from the real root ``.env`` and from live clients.

``pharma_settings.load_env`` reads ``$PHARMA_ENV_FILE`` first, so pointing it at
an empty file stops a console script's ``main`` from loading real settings or
secrets into ``os.environ`` during a test.

``_no_live_clients`` swaps out each client the scoring CLI builds and stops
every httpx2 socket transport, so a test that forgets a fake fails loudly and
sends nothing. A test that needs a client patches its own over the guard.
"""

from __future__ import annotations

from pathlib import Path
from typing import NoReturn

import httpx2
import pytest

from pharma_eval.scoring import cli as score_cli
from pharma_eval.scoring.recording import CapturingTransport
from pharma_settings import ENV_FILE_VAR

LIVE_GATEWAY = "live Gateway in tests"
LIVE_HTTP = "live HTTP in tests"


class LiveClientInTests(BaseException):
    """A live client used in a test. It is a BaseException, so the anthropic
    SDK's retry loop, which catches Exception, cannot turn it into a
    connection error and an infra exit."""


class _NoLiveGateway:
    def __init__(self, *_args: object, **_kwargs: object) -> None:
        raise LiveClientInTests(LIVE_GATEWAY)

    @classmethod
    def from_env(cls, *_args: object, **_kwargs: object) -> NoReturn:
        raise LiveClientInTests(LIVE_GATEWAY)


class _NoLiveTransport(httpx2.BaseTransport):
    def handle_request(self, request: httpx2.Request) -> NoReturn:
        raise LiveClientInTests(LIVE_GATEWAY)


def _no_capture() -> CapturingTransport:
    return CapturingTransport(_NoLiveTransport())


def _no_http(_self: httpx2.HTTPTransport, _request: httpx2.Request) -> NoReturn:
    raise LiveClientInTests(LIVE_HTTP)


async def _no_async_http(
    _self: httpx2.AsyncHTTPTransport, _request: httpx2.Request
) -> NoReturn:
    raise LiveClientInTests(LIVE_HTTP)


@pytest.fixture(autouse=True)
def _empty_env_file(
    tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = Path(tmp_path_factory.getbasetemp()) / "empty.env"
    path.touch()
    monkeypatch.setenv(ENV_FILE_VAR, str(path))


@pytest.fixture(autouse=True)
def _no_live_clients(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(score_cli, "Gateway", _NoLiveGateway)
    monkeypatch.setattr(score_cli, "CapturingTransport", _no_capture)
    monkeypatch.setattr(httpx2.HTTPTransport, "handle_request", _no_http)
    monkeypatch.setattr(
        httpx2.AsyncHTTPTransport, "handle_async_request", _no_async_http
    )
