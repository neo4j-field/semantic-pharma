"""Replay recorded Azure REST responses through azure-core, with no network.

``ReplayTransport`` is azure-core's own ``RequestsTransport`` over a
``requests`` session whose only adapter serves fixtures. So every azure-core
client (``PipelineClient``, the ``azure-mgmt-*`` clients and
``azure-storage-file-datalake``) reads a replayed response exactly as it reads
a live one, streaming included.

A fixture file is ``tests/fixtures/azure/<area>/<name>.json``::

    {"source": "docs", "doc": "<Microsoft Learn URL>",
     "request": {"method": "GET", "url": "https://..."},
     "response": {"status": 200, "headers": {...}, "body": {...}}}

Matching rule: the method, scheme, host and path must be equal (method and
host ignore case). The query must hold the same name and value pairs in any
order, except ``api-version``, which is compared only when the fixture's URL
names it. So an SDK's own ``api-version`` does not make a fixture brittle, and
every other parameter still has to match. The path is compared as sent, with
no percent-decoding, and the host includes any port, so ``host:443`` does not
match ``host``. Responses for the same request are served in the order given. A
request with no response left raises ``UnrecordedRequestError``, so an empty
transport fails on any request.

The body is served as JSON, so a recorded ``Content-Length``,
``Content-Encoding`` or ``Transfer-Encoding`` no longer describes it. Those
headers are dropped, and ``Content-Length`` is set to the served length.
"""

from __future__ import annotations

import io
import json
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from http import HTTPStatus
from pathlib import Path
from typing import Any, Literal
from urllib.parse import parse_qsl, urlsplit

import httpx
import requests
from azure.core.credentials import AccessToken
from azure.core.pipeline.transport import RequestsTransport
from pydantic import BaseModel, ConfigDict, JsonValue
from requests.adapters import BaseAdapter
from requests.structures import CaseInsensitiveDict
from urllib3 import HTTPResponse

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "azure"
_UNPINNED = "api-version"
# Headers that describe the recorded wire body, not the body replay serves.
_WIRE_HEADERS = frozenset({"content-length", "content-encoding", "transfer-encoding"})


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class RecordedRequest(_Model):
    method: str
    url: str


class RecordedResponse(_Model):
    # HTTPStatus, so an unknown code such as 299 fails when the fixture loads.
    status: HTTPStatus
    headers: dict[str, str] = {}
    body: JsonValue = None


class Fixture(_Model):
    """Source "synthesized" means a hand-built body, not Microsoft's documented one."""

    source: Literal["docs", "recorded", "synthesized"]
    doc: str | None = None
    request: RecordedRequest
    response: RecordedResponse


class StaticCredential:
    """A ``TokenCredential`` with a fixed fake token. Nothing is fetched."""

    def get_token(self, *scopes: str, **kwargs: Any) -> AccessToken:  # noqa: ANN401
        return AccessToken("fake-token", 4_102_444_800)


class StaticAsyncCredential:
    """An ``AsyncTokenCredential`` with a fixed fake token, for msgraph-sdk."""

    async def get_token(self, *scopes: str, **kwargs: Any) -> AccessToken:  # noqa: ANN401
        return AccessToken("fake-token", 4_102_444_800)

    async def close(self) -> None:
        """Nothing to release."""

    async def __aenter__(self) -> StaticAsyncCredential:
        return self

    async def __aexit__(self, *args: object) -> None:
        await self.close()


class UnrecordedRequestError(AssertionError):
    """A request reached the replay transport with no response left for it."""


def _refuse_graph(request: httpx.Request) -> httpx.Response:
    raise UnrecordedRequestError(
        f"no recorded response for {request.method} {request.url}"
    )


def unrecorded_graph_transport() -> httpx.MockTransport:
    """An httpx transport for msgraph-sdk that fails on any request."""
    return httpx.MockTransport(_refuse_graph)


@dataclass(frozen=True)
class ReceivedRequest:
    method: str
    url: str
    headers: Mapping[str, str | bytes]
    body: bytes | None


def load_fixture(area: str, name: str, *, root: Path = FIXTURES) -> Fixture:
    """Read and validate ``<root>/<area>/<name>.json``."""
    path = root / area / f"{name}.json"
    return Fixture.model_validate_json(path.read_text())


def _key(method: str, url: str, pinned: frozenset[str]) -> tuple[object, ...]:
    parts = urlsplit(url)
    query = sorted(
        (name, value)
        for name, value in parse_qsl(parts.query, keep_blank_values=True)
        if name != _UNPINNED or _UNPINNED in pinned
    )
    host = parts.netloc.lower()
    return (method.upper(), parts.scheme.lower(), host, parts.path, tuple(query))


def _pinned(url: str) -> frozenset[str]:
    query = urlsplit(url).query
    return frozenset(name for name, _ in parse_qsl(query, keep_blank_values=True))


def _body(request: requests.PreparedRequest) -> bytes | None:
    match request.body:
        case None | bytes():
            return request.body
        case str():
            return request.body.encode()
        case other:
            raise TypeError(f"replay cannot record a {type(other).__name__} body")


def _response(
    recorded: RecordedResponse, prepared: requests.PreparedRequest
) -> requests.Response:
    content = b"" if recorded.body is None else json.dumps(recorded.body).encode()
    headers = {
        name: value
        for name, value in recorded.headers.items()
        if name.lower() not in _WIRE_HEADERS
    }
    headers["Content-Length"] = str(len(content))
    response = requests.Response()
    response.status_code = int(recorded.status)
    response.reason = recorded.status.phrase
    response.headers = CaseInsensitiveDict(headers)
    response.raw = HTTPResponse(
        body=io.BytesIO(content),
        headers=headers,
        status=int(recorded.status),
        preload_content=False,
    )
    response.url = prepared.url or ""
    response.request = prepared
    return response


class _ReplayAdapter(BaseAdapter):
    def __init__(self, fixtures: Iterable[Fixture]) -> None:
        super().__init__()
        self.unused = list(fixtures)
        self.received: list[ReceivedRequest] = []

    def send(  # type: ignore[override]
        self, request: requests.PreparedRequest, **kwargs: object
    ) -> requests.Response:
        method, url = request.method or "", request.url or ""
        headers = CaseInsensitiveDict(request.headers)
        self.received.append(ReceivedRequest(method, url, headers, _body(request)))
        for index, fixture in enumerate(self.unused):
            recorded = fixture.request
            pinned = _pinned(recorded.url)
            if _key(method, url, pinned) == _key(recorded.method, recorded.url, pinned):
                del self.unused[index]
                return _response(fixture.response, request)
        raise UnrecordedRequestError(f"no recorded response for {method} {url}")

    def close(self) -> None:
        """Nothing to release: no connection is ever opened."""


# azure-core exports RequestsTransport through a lazy module __getattr__, so
# mypy sees it as Any.
class ReplayTransport(RequestsTransport):  # type: ignore[misc]
    """An azure-core sync transport that serves only the given fixtures."""

    def __init__(self, fixtures: Iterable[Fixture]) -> None:
        self._adapter = _ReplayAdapter(fixtures)
        session = requests.Session()
        session.trust_env = False
        for prefix in ("https://", "http://"):
            session.mount(prefix, self._adapter)
        super().__init__(session=session, session_owner=False)

    @property
    def received(self) -> list[ReceivedRequest]:
        return self._adapter.received

    def assert_all_used(self) -> None:
        if self._adapter.unused:
            left = [f"{f.request.method} {f.request.url}" for f in self._adapter.unused]
            raise AssertionError(f"recorded responses never requested: {left}")


class NoSleepReplay(ReplayTransport):
    """Replay without the real waits between retries."""

    def sleep(self, duration: float) -> None:
        """Do not wait."""
