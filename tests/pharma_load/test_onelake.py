"""The OneLake client over azure-storage-file-datalake, replayed with no network.

Rules:

- Paths are relative to the Lakehouse folder. Every request names the
  workspace id as the file system and starts its path with the Lakehouse id.
- ``list(path)`` returns the names directly under ``path`` in service order,
  through one non-recursive listing that follows every page.
- ``exists(path)`` is True when the path is found and False only on a 404.
- ``delete_directory(path)`` deletes the folder and everything under it.
- ``upload(path, data)`` creates or replaces the file: create with no
  ``If-None-Match``, append ``data`` at 0, then flush at ``len(data)``.
- Every other error, including a 403 or 500 on ``exists`` and ``list``, a 404
  on delete, a failed sign-in and a network failure, raises ``OneLakeError``,
  a ``LoadError`` that names the call, the path and any HTTP status.
- An empty path, a leading or trailing ``/``, or an empty, ``.`` or ``..``
  segment raises ``OneLakeError`` before any request, on every call. So does
  an empty upload, which the SDK would otherwise skip without a word.
- A delete follows ``x-ms-continuation`` until the service sends none.
- An empty replay transport fails on every call, so nothing is sent unseen.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any
from urllib.parse import parse_qs, urlsplit

import pytest
from azure.core.credentials import AccessToken
from azure.core.exceptions import (
    ClientAuthenticationError,
    HttpResponseError,
    ServiceRequestError,
)
from azure.core.pipeline.transport import HttpTransport

from pharma_load.azure_auth import AzureAuth
from pharma_load.onelake import OneLake, OneLakeError
from pharma_load.report import LoadError

from ..azure_replay import (
    ReplayTransport,
    StaticCredential,
    UnrecordedRequestError,
    load_fixture,
)

WORKSPACE_ID = "11111111-1111-1111-1111-111111111111"
LAKEHOUSE_ID = "22222222-2222-2222-2222-222222222222"
DATA = b"PAR1fakePAR1"
# The storage SDK's ExponentialRetry tries a 500 once and retries it 3 times.
ATTEMPTS_ON_500 = 4


@pytest.fixture(autouse=True)
def no_backoff(monkeypatch: pytest.MonkeyPatch) -> None:
    """Skip the SDK's retry backoff. Its child clients wrap the transport in a
    ``TransportWrapper`` that sleeps through ``HttpTransport.sleep``."""
    monkeypatch.setattr(HttpTransport, "sleep", lambda _self, _seconds: None)


def replay(*names: str) -> ReplayTransport:
    return ReplayTransport(load_fixture("dfs", name) for name in names)


def onelake(transport: ReplayTransport, credential: Any = None) -> OneLake:  # noqa: ANN401
    auth = AzureAuth(credential=credential or StaticCredential(), transport=transport)
    return OneLake(auth, WORKSPACE_ID, LAKEHOUSE_ID)


def query(url: str) -> dict[str, list[str]]:
    return parse_qs(urlsplit(url).query)


def test_list_returns_the_names_directly_under_the_folder() -> None:
    transport = replay("list_tables")
    assert onelake(transport).list("Tables") == ("dbo",)
    [received] = transport.received
    assert query(received.url)["directory"] == [f"{LAKEHOUSE_ID}/Tables"]
    assert query(received.url)["recursive"] == ["false"]
    assert received.headers["Authorization"] == "Bearer fake-token"
    transport.assert_all_used()


def test_list_follows_every_page() -> None:
    transport = replay("list_tables_dbo", "list_tables_dbo_page2")
    names = onelake(transport).list("Tables/dbo")
    assert names == ("table_a", "table_b", "table_c")
    assert query(transport.received[1].url)["continuation"] == ["page2token"]
    transport.assert_all_used()


def test_exists_is_true_when_found_and_false_on_404() -> None:
    transport = replay("head_found", "head_404")
    client = onelake(transport)
    assert client.exists("Tables/dbo/table_a") is True
    assert client.exists("Tables/dbo/table_a") is False
    assert [r.method for r in transport.received] == ["HEAD", "HEAD"]
    transport.assert_all_used()


@pytest.mark.parametrize(
    ("call", "fixture", "status"),
    [
        pytest.param("exists", "head_403", 403, id="exists-403"),
        pytest.param("exists", "head_500", 500, id="exists-500"),
        pytest.param("list", "list_403", 403, id="list-403"),
        pytest.param("list", "list_500", 500, id="list-500"),
    ],
)
def test_failed_reads_raise(call: str, fixture: str, status: int) -> None:
    code = {403: "AuthorizationPermissionMismatch", 500: "InternalError"}[status]
    attempts = ATTEMPTS_ON_500 if status == 500 else 1
    transport = replay(*[fixture] * attempts)
    client = onelake(transport)
    path = "Tables/dbo/table_a" if call == "exists" else "Tables"
    read: Callable[[str], object] = getattr(client, call)
    with pytest.raises(
        OneLakeError, match=f"OneLake {call} {path} failed: HTTP {status} {code}:"
    ) as info:
        read(path)
    assert isinstance(info.value.__cause__, HttpResponseError)
    assert issubclass(OneLakeError, LoadError)
    transport.assert_all_used()


def test_delete_directory_deletes_recursively() -> None:
    transport = replay("delete")
    onelake(transport).delete_directory("Files/smoke")
    [received] = transport.received
    assert received.method == "DELETE"
    assert urlsplit(received.url).path == f"/{WORKSPACE_ID}/{LAKEHOUSE_ID}/Files/smoke"
    assert query(received.url)["recursive"] == ["true"]
    transport.assert_all_used()


def test_delete_follows_every_continuation() -> None:
    transport = replay("delete_page1", "delete_page2")
    onelake(transport).delete_directory("Files/smoke")
    first, second = transport.received
    assert "continuation" not in query(first.url)
    assert query(second.url)["continuation"] == ["deletetoken"]
    transport.assert_all_used()


def test_delete_of_a_missing_folder_raises() -> None:
    transport = replay("delete_404")
    with pytest.raises(
        OneLakeError,
        match="OneLake delete_directory Files/smoke failed: HTTP 404 PathNotFound:",
    ):
        onelake(transport).delete_directory("Files/smoke")
    transport.assert_all_used()


def test_upload_creates_appends_and_flushes_with_overwrite() -> None:
    transport = replay("upload_create", "upload_append", "upload_flush")
    onelake(transport).upload("Files/smoke/smoke.parquet", DATA)
    create, append, flush = transport.received
    file_path = f"/{WORKSPACE_ID}/{LAKEHOUSE_ID}/Files/smoke/smoke.parquet"
    assert [(r.method, urlsplit(r.url).path) for r in transport.received] == [
        ("PUT", file_path),
        ("PATCH", file_path),
        ("PATCH", file_path),
    ]
    assert query(create.url) == {"resource": ["file"]}
    assert "If-None-Match" not in create.headers
    assert not create.body
    assert query(append.url) == {"action": ["append"], "position": ["0"]}
    assert append.body == DATA
    assert query(flush.url)["position"] == [str(len(DATA))]
    assert flush.headers["If-Match"] == '"0x8DE0000000000B1"'
    assert not flush.body
    transport.assert_all_used()


@pytest.mark.parametrize(
    "call",
    [
        pytest.param(lambda c: c.list("Tables"), id="list"),
        pytest.param(lambda c: c.exists("Tables/dbo/table_a"), id="exists"),
        pytest.param(lambda c: c.delete_directory("Files/smoke"), id="delete"),
        pytest.param(lambda c: c.upload("Files/smoke/a.parquet", DATA), id="upload"),
    ],
)
def test_an_empty_transport_fails_on_every_call(
    call: Callable[[OneLake], object],
) -> None:
    transport = replay()
    with pytest.raises(UnrecordedRequestError):
        call(onelake(transport))
    assert len(transport.received) == 1


CALLS: dict[str, Callable[[OneLake, str], object]] = {
    "list": lambda c, p: c.list(p),
    "exists": lambda c, p: c.exists(p),
    "delete_directory": lambda c, p: c.delete_directory(p),
    "upload": lambda c, p: c.upload(p, DATA),
}


@pytest.mark.parametrize("name", CALLS)
@pytest.mark.parametrize(
    "path",
    ["", "/Files/smoke", "Files/smoke/", "Tables//t", "./Files", "Files/../x", ".."],
)
def test_a_bad_path_raises_before_any_request(name: str, path: str) -> None:
    transport = replay()
    with pytest.raises(OneLakeError, match="not a Lakehouse path"):
        CALLS[name](onelake(transport), path)
    assert transport.received == []


def test_an_empty_upload_raises_before_any_request() -> None:
    transport = replay()
    with pytest.raises(
        OneLakeError, match=r"OneLake upload Files/smoke/a\.parquet failed: no data"
    ):
        onelake(transport).upload("Files/smoke/a.parquet", b"")
    assert transport.received == []


class _FailingCredential:
    def get_token(self, *scopes: str, **kwargs: Any) -> AccessToken:  # noqa: ANN401
        raise ClientAuthenticationError("sign-in failed")


def test_a_failed_sign_in_is_wrapped() -> None:
    transport = replay()
    client = onelake(transport, credential=_FailingCredential())
    with pytest.raises(
        OneLakeError, match="OneLake list Tables failed: sign-in failed"
    ):
        client.list("Tables")
    assert transport.received == []


def test_a_network_failure_is_wrapped(monkeypatch: pytest.MonkeyPatch) -> None:
    transport = replay()

    def unreachable(*args: object, **kwargs: object) -> None:
        raise ServiceRequestError("connection refused")

    monkeypatch.setattr(transport, "send", unreachable)
    with pytest.raises(
        OneLakeError, match="OneLake exists Files/smoke failed: connection refused"
    ):
        onelake(transport).exists("Files/smoke")
