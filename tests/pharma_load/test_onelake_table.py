"""The OneLake table API client, replayed with no network.

Rules:

- ``columns(schema, table)`` sends one GET to
  ``/delta/{workspace_id}/{item_id}/api/2.1/unity-catalog/tables/{item_id}.{schema}.{table}``
  with a bearer token for the storage scope, and returns the columns in
  ``position`` order, each with its name, type name and nullability.
- A response with ``columns: null`` or an empty list raises
  ``OneLakeTableError``. It never reads as a table with no columns.
- A 403, a 500 (after the retries), a body that does not fit, a failed
  sign-in and a network failure raise ``OneLakeTableError``, a ``LoadError``
  that names the table and any HTTP status.
- An empty replay transport fails on the call, so nothing is sent unseen.
"""

from __future__ import annotations

from typing import Any

import pytest
from azure.core import PipelineClient
from azure.core.credentials import AccessToken
from azure.core.exceptions import ClientAuthenticationError, ServiceRequestError
from azure.core.rest import HttpRequest

from pharma_load.azure_auth import AzureAuth
from pharma_load.onelake_table import (
    STORAGE_SCOPE,
    OneLakeTableError,
    OneLakeTables,
    TableColumn,
)
from pharma_load.report import LoadError

from ..azure_replay import (
    Fixture,
    NoSleepReplay,
    ReplayTransport,
    StaticCredential,
    UnrecordedRequestError,
    load_fixture,
)

WORKSPACE_ID = "11111111-1111-1111-1111-111111111111"
LAKEHOUSE_ID = "22222222-2222-2222-2222-222222222222"
# The id form of this address is not proven. Learn's get-table sample uses
# names only (testlh.Lakehouse.dbo.<table>), and the onelake_table fixtures
# are "docs", not recorded. Step L must call get-table once by id and
# record get_table.json before these tests count as evidence the id form works.
TABLE_URL = (
    f"https://onelake.table.fabric.microsoft.com/delta/{WORKSPACE_ID}/{LAKEHOUSE_ID}"
    f"/api/2.1/unity-catalog/tables/{LAKEHOUSE_ID}.dbo.table_a"
)
# azure-core's RetryPolicy tries a 500 once and retries it 3 times.
ATTEMPTS_ON_500 = 4


def with_body(body: object) -> Fixture:
    """The get-table fixture with its response body replaced."""
    data = load_fixture("onelake_table", "get_table").model_dump(mode="json")
    data["response"]["body"] = body
    return Fixture.model_validate(data)


def tables(transport: ReplayTransport, credential: Any = None) -> OneLakeTables:  # noqa: ANN401
    auth = AzureAuth(credential=credential or StaticCredential(), transport=transport)
    return OneLakeTables(auth, WORKSPACE_ID, LAKEHOUSE_ID)


def test_columns_reads_the_table_in_position_order() -> None:
    transport = ReplayTransport([load_fixture("onelake_table", "get_table")])
    columns = tables(transport).columns("dbo", "table_a")
    assert columns == (
        TableColumn(name="MATERIAL_ID", type_name="string", nullable=False, position=0),
        TableColumn(name="NDC", type_name="string", nullable=True, position=1),
    )
    [received] = transport.received
    assert (received.method, received.url) == ("GET", TABLE_URL)
    assert received.headers["Authorization"] == "Bearer fake-token"
    transport.assert_all_used()


def test_table_url_names_the_get_table_call() -> None:
    assert tables(ReplayTransport([])).table_url("dbo", "table_a") == TABLE_URL


class _ScopeCredential:
    def __init__(self) -> None:
        self.scopes: list[tuple[str, ...]] = []

    def get_token(self, *scopes: str, **kwargs: Any) -> AccessToken:  # noqa: ANN401
        self.scopes.append(scopes)
        return AccessToken("fake-token", 4_102_444_800)


def test_the_token_is_for_the_storage_scope() -> None:
    credential = _ScopeCredential()
    transport = ReplayTransport([load_fixture("onelake_table", "get_table")])
    tables(transport, credential).columns("dbo", "table_a")
    assert STORAGE_SCOPE == "https://storage.azure.com/.default"
    assert credential.scopes == [(STORAGE_SCOPE,)]


@pytest.mark.parametrize(
    "body",
    [
        pytest.param({"name": "table_a", "columns": None}, id="null"),
        pytest.param({"name": "table_a", "columns": []}, id="empty"),
        pytest.param({"name": "table_a"}, id="missing"),
    ],
)
def test_no_columns_is_a_failure(body: object) -> None:
    transport = ReplayTransport([with_body(body)])
    with pytest.raises(
        OneLakeTableError, match=r"dbo\.table_a failed: the response has no columns"
    ):
        tables(transport).columns("dbo", "table_a")
    transport.assert_all_used()


@pytest.mark.parametrize("key", ["type_name", "nullable", "position"])
def test_a_malformed_column_raises(key: str) -> None:
    fixture = load_fixture("onelake_table", "get_table").model_dump(mode="json")
    body = fixture["response"]["body"]
    column = {name: value for name, value in body["columns"][0].items() if name != key}
    transport = ReplayTransport([with_body({**body, "columns": [column]})])
    with pytest.raises(OneLakeTableError, match="malformed"):
        tables(transport).columns("dbo", "table_a")


@pytest.mark.parametrize(
    ("fixture", "attempts", "status"),
    [
        pytest.param("get_table_403", 1, 403, id="403"),
        pytest.param("get_table_500", ATTEMPTS_ON_500, 500, id="500"),
    ],
)
def test_a_failed_read_raises(fixture: str, attempts: int, status: int) -> None:
    transport = NoSleepReplay([load_fixture("onelake_table", fixture)] * attempts)
    with pytest.raises(
        OneLakeTableError,
        match=rf"OneLake table API GET dbo\.table_a failed: HTTP {status}",
    ):
        tables(transport).columns("dbo", "table_a")
    assert issubclass(OneLakeTableError, LoadError)
    assert len(transport.received) == attempts
    transport.assert_all_used()


def test_an_error_body_is_added_to_the_message() -> None:
    fixture = load_fixture("onelake_table", "get_table_403")
    transport = ReplayTransport([fixture])
    with pytest.raises(OneLakeTableError) as raised:
        tables(transport).columns("dbo", "table_a")
    assert str(raised.value) == (
        "OneLake table API GET dbo.table_a failed: HTTP 403: PERMISSION_DENIED: "
        "User does not have SELECT on table "
        "22222222-2222-2222-2222-222222222222.dbo.table_a."
    )


@pytest.mark.parametrize(
    "body",
    [
        pytest.param("<html>Forbidden</html>", id="json-string"),
        pytest.param({"message": "no code"}, id="no-error-code"),
    ],
)
def test_an_error_body_that_does_not_fit_keeps_only_the_status(body: object) -> None:
    data = load_fixture("onelake_table", "get_table_403").model_dump(mode="json")
    data["response"]["body"] = body
    transport = ReplayTransport([Fixture.model_validate(data)])
    with pytest.raises(OneLakeTableError) as raised:
        tables(transport).columns("dbo", "table_a")
    assert str(raised.value) == "OneLake table API GET dbo.table_a failed: HTTP 403"


@pytest.mark.parametrize(
    "body",
    [
        pytest.param({"error_code": "PERMISSION_DENIED"}, id="no-message"),
        pytest.param(
            {"error_code": "PERMISSION_DENIED", "message": None}, id="null-message"
        ),
    ],
)
def test_an_error_code_without_a_message_keeps_the_code(body: object) -> None:
    data = load_fixture("onelake_table", "get_table_403").model_dump(mode="json")
    data["response"]["body"] = body
    transport = ReplayTransport([Fixture.model_validate(data)])
    with pytest.raises(OneLakeTableError) as raised:
        tables(transport).columns("dbo", "table_a")
    assert str(raised.value) == (
        "OneLake table API GET dbo.table_a failed: HTTP 403: PERMISSION_DENIED"
    )


class _RawResponse:
    """A response whose body is raw bytes, not JSON. Replay serves only JSON."""

    status_code = 403
    content = b"<html>Forbidden</html>"


def test_a_body_that_is_not_json_keeps_only_the_status(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    urls: list[str] = []

    def send_request(
        _self: object, request: HttpRequest, **_kwargs: object
    ) -> _RawResponse:
        urls.append(request.url)
        return _RawResponse()

    monkeypatch.setattr(PipelineClient, "send_request", send_request)
    with pytest.raises(OneLakeTableError) as raised:
        tables(ReplayTransport([])).columns("dbo", "table_a")
    assert str(raised.value) == "OneLake table API GET dbo.table_a failed: HTTP 403"
    assert urls == [TABLE_URL]


class _FailingCredential:
    def get_token(self, *scopes: str, **kwargs: Any) -> AccessToken:  # noqa: ANN401
        raise ClientAuthenticationError("sign-in failed")


def test_a_failed_sign_in_is_wrapped() -> None:
    transport = ReplayTransport([])
    with pytest.raises(OneLakeTableError, match="failed: sign-in failed"):
        tables(transport, _FailingCredential()).columns("dbo", "table_a")
    assert transport.received == []


def test_a_network_failure_is_wrapped(monkeypatch: pytest.MonkeyPatch) -> None:
    transport = NoSleepReplay([])

    def unreachable(*args: object, **kwargs: object) -> None:
        raise ServiceRequestError("connection refused")

    monkeypatch.setattr(transport, "send", unreachable)
    with pytest.raises(OneLakeTableError, match="failed: connection refused"):
        tables(transport).columns("dbo", "table_a")


def test_an_empty_transport_fails_on_the_call() -> None:
    transport = ReplayTransport([])
    with pytest.raises(UnrecordedRequestError):
        tables(transport).columns("dbo", "table_a")
    assert len(transport.received) == 1
