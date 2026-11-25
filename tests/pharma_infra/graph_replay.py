"""Replay of Microsoft Graph fixtures through ``httpx.MockTransport``.

Shared by the Entra wrapper tests and the principals tests.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from urllib.parse import parse_qsl, urlsplit

import httpx
from pydantic import JsonValue

from pharma_infra.core.context import Context
from pharma_load.azure_auth import AzureAuth

# The private names are azure_replay's matching rule and wire-header list,
# reused so Graph replay matches exactly as azure-core replay does.
from ..azure_replay import (
    _WIRE_HEADERS,
    Fixture,
    RecordedRequest,
    RecordedResponse,
    ReplayTransport,
    StaticAsyncCredential,
    StaticCredential,
    UnrecordedRequestError,
    _key,
    _pinned,
    load_fixture,
)
from .conftest import ContextFactory


@dataclass(frozen=True)
class Sent:
    method: str
    path: str
    query: dict[str, str]
    body: JsonValue


def _served(recorded: RecordedResponse) -> httpx.Response:
    headers = {
        name: value
        for name, value in recorded.headers.items()
        if name.lower() not in _WIRE_HEADERS
    }
    status = int(recorded.status)
    if recorded.body is None:
        return httpx.Response(status, headers=headers)
    return httpx.Response(status, headers=headers, json=recorded.body)


@dataclass
class GraphReplay:
    """Serves each fixture once, by the matching rule in ``azure_replay``."""

    unused: list[Fixture]
    sent: list[Sent] = field(default_factory=list)

    def __call__(self, request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        parts = urlsplit(url)
        body = json.loads(request.content) if request.content else None
        query = dict(parse_qsl(parts.query, keep_blank_values=True))
        self.sent.append(Sent(request.method, parts.path, query, body))
        for index, fixture in enumerate(self.unused):
            recorded = fixture.request
            pinned = _pinned(recorded.url)
            if _key(request.method, url, pinned) == _key(
                recorded.method, recorded.url, pinned
            ):
                del self.unused[index]
                return _served(fixture.response)
        raise UnrecordedRequestError(f"no recorded response for {request.method} {url}")

    def assert_all_used(self) -> None:
        if self.unused:
            left = [f"{f.request.method} {f.request.url}" for f in self.unused]
            raise AssertionError(f"recorded responses never requested: {left}")


def graph_ctx(make_ctx: ContextFactory, transport: httpx.AsyncBaseTransport) -> Context:
    auth = AzureAuth(
        StaticCredential(),
        ReplayTransport([]),
        graph_credential=StaticAsyncCredential(),
        graph_transport=transport,
    )
    return make_ctx(azure=auth)


def at(fixture: Fixture, method: str, url: str) -> Fixture:
    """The fixture's response, recorded for another request."""
    request = RecordedRequest(method=method, url=url)
    return fixture.model_copy(update={"request": request})


def serve(served: GraphReplay, *items: str | Fixture) -> None:
    served.unused += [
        load_fixture("graph", i) if isinstance(i, str) else i for i in items
    ]
