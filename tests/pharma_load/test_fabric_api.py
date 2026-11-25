"""The Fabric REST transport, driven over recorded responses.

Rules:

- Every request goes through one azure-core pipeline to
  ``https://api.fabric.microsoft.com/v1`` with a bearer token for the Fabric
  scope. Retries and operation polls sleep through the injected ``sleep``.
- ``list_all`` follows ``continuationUri`` until a page has none. A page with
  a ``continuationToken`` but no ``continuationUri`` raises.
- A 202 is polled at its ``Location``, waiting each ``Retry-After`` first.
  ``Succeeded`` ends the wait. ``send_for_result`` then reads ``/result``,
  and ``send_and_wait`` reads nothing more. ``Failed`` raises with the
  operation's error. A wait past ``poll_timeout_s`` raises. A 200 or 201 is
  returned as it is, with no poll.
- Any status of 400 or more raises ``FabricApiError`` with the HTTP status
  and the Fabric ``errorCode``. A 404 raises ``FabricNotFoundError`` and a
  409 raises ``FabricConflictError``. An azure-core error never leaks.
- ``parse`` raises on a body that does not fit its model. ``one_named``
  returns None for no match and raises for two or more.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any

import pytest
from azure.core.credentials import AccessToken
from azure.core.exceptions import (
    AzureError,
    ClientAuthenticationError,
    HttpResponseError,
    ServiceRequestError,
)

from pharma_load.azure_auth import AzureAuth
from pharma_load.fabric_api import (
    FabricApiError,
    FabricClient,
    FabricConflictError,
    FabricModel,
    FabricNotFoundError,
    Pacing,
    Page,
    one_named,
    parse,
)
from pharma_load.report import LoadError

from ..azure_replay import (
    Fixture,
    ReplayTransport,
    StaticCredential,
    UnrecordedRequestError,
    load_fixture,
)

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
) -> Fixture:
    """A fixture file, optionally with its response body, status or headers changed."""
    data = load_fixture("fabric", name).model_dump(mode="json")
    response = data["response"]
    if body != "keep":
        response["body"] = body
    if status is not None:
        response["status"] = status
    response["headers"].update(headers or {})
    return Fixture.model_validate(data)


def error_fx(name: str, status: int, code: str) -> Fixture:
    return fx(name, status=status, body={"errorCode": code, "message": "no"})


@contextmanager
def replay() -> Iterator[Make]:
    """Build clients over replay transports, and check each used every response."""
    transports: list[ReplayTransport] = []

    def build(
        *fixtures: Fixture | str, retry_total: int = 0, poll_timeout_s: float = 1800.0
    ) -> tuple[FabricClient, ReplayTransport, FakeTime]:
        loaded = [fx(f) if isinstance(f, str) else f for f in fixtures]
        transport = ReplayTransport(loaded)
        transports.append(transport)
        time = FakeTime()
        auth = AzureAuth(credential=StaticCredential(), transport=transport)
        pacing = Pacing(time.sleep, time.clock, retry_total, poll_timeout_s)
        return FabricClient(auth, pacing), transport, time

    yield build
    for transport in transports:
        transport.assert_all_used()


@pytest.fixture
def make() -> Iterator[Make]:
    with replay() as build:
        yield build


def sent(transport: ReplayTransport) -> list[str]:
    return [f"{r.method} {r.url}" for r in transport.received]


def body(transport: ReplayTransport, index: int) -> Any:  # noqa: ANN401
    raw = transport.received[index].body
    assert raw is not None
    return json.loads(raw)


class Thing(FabricModel):
    """A minimal item model for the transport tests."""

    id: str
    display_name: str


def get_thing(client: FabricClient) -> Thing:
    return parse(Thing, client.send("GET", f"/workspaces/{WS}"))


def test_send_is_a_bearer_request_parsed_into_its_model(make: Make) -> None:
    client, transport, _ = make("workspace_get")
    thing = get_thing(client)
    assert (thing.id, thing.display_name) == (WS, "example-ws")
    assert sent(transport) == [f"GET {BASE}/workspaces/{WS}"]
    assert transport.received[0].headers["Authorization"] == "Bearer fake-token"


@pytest.mark.parametrize(
    ("status", "code", "kind"),
    [
        (404, "WorkspaceNotFound", FabricNotFoundError),
        (409, "Conflict", FabricConflictError),
        (403, "InsufficientPrivileges", FabricApiError),
        (500, "InternalError", FabricApiError),
    ],
)
def test_errors_carry_status_and_code(
    make: Make, status: int, code: str, kind: type[FabricApiError]
) -> None:
    client, _, _ = make(error_fx("workspace_get", status, code))
    with pytest.raises(kind) as raised:
        get_thing(client)
    assert (raised.value.status, raised.value.error_code) == (status, code)
    assert isinstance(raised.value, LoadError)
    assert type(raised.value) is kind


def test_a_retry_sleeps_through_the_injected_sleep(make: Make) -> None:
    busy = fx("workspace_get", status=503, body=None, headers={"Retry-After": "7"})
    client, _, time = make(busy, "workspace_get", retry_total=1)
    assert get_thing(client).id == WS
    assert time.sleeps == [7.0]


def test_list_all_follows_continuation_across_pages(make: Make) -> None:
    client, transport, _ = make("workspaces_list", "workspaces_list_page2")
    names = [t.display_name for t in client.list_all(Page[Thing], "/workspaces")]
    assert names == ["example-ws", "other-ws", "dup-ws", "dup-ws"]
    assert sent(transport)[1].endswith(
        "/workspaces?continuationToken=LDEsMTAwMDAwLDA%3D"
    )


def test_a_token_without_a_uri_raises(make: Make) -> None:
    page = load_fixture("fabric", "workspaces_list").response.body
    assert isinstance(page, dict)
    client, _, _ = make(fx("workspaces_list", body={**page, "continuationUri": None}))
    with pytest.raises(FabricApiError, match="continuationUri"):
        client.list_all(Page[Thing], "/workspaces")


@pytest.mark.parametrize(("name", "expected"), [("other-ws", WS2), ("absent", None)])
def test_one_named(make: Make, name: str, expected: str | None) -> None:
    client, _, _ = make("workspaces_list", "workspaces_list_page2")
    found = one_named(client.list_all(Page[Thing], "/workspaces"), name, "things")
    assert (found.id if found else None) == expected


def test_two_name_matches_raise(make: Make) -> None:
    client, _, _ = make("workspaces_list", "workspaces_list_page2")
    things = client.list_all(Page[Thing], "/workspaces")
    with pytest.raises(FabricApiError, match="2 things named 'dup-ws'"):
        one_named(things, "dup-ws", "things")


CREATE = f"/workspaces/{WS}/lakehouses"


def test_send_for_result_polls_then_reads_the_result(make: Make) -> None:
    client, transport, time = make(
        "lakehouse_create_202",
        "operation_running",
        "operation_succeeded",
        "lakehouse_create_result",
    )
    response = client.send_for_result("POST", CREATE, {"displayName": "example_lh"})
    assert parse(Thing, response).id == LH
    assert body(transport, 0) == {"displayName": "example_lh"}
    assert sent(transport)[1:] == [
        f"GET {OP_URL}",
        f"GET {OP_URL}",
        f"GET {OP_URL}/result",
    ]
    assert time.sleeps == [30.0, 20.0]


def test_send_for_result_returns_a_201_without_polling(make: Make) -> None:
    done = {"id": LH, "displayName": "example_lh"}
    client, transport, time = make(fx("lakehouse_create_202", status=201, body=done))
    assert parse(Thing, client.send_for_result("POST", CREATE, {})).id == LH
    assert (len(transport.received), time.sleeps) == (1, [])


LOAD = f"/workspaces/{WS}/lakehouses/{LH}/schemas/dbo/tables/drug/load?beta=True"


def test_send_and_wait_reads_no_result(make: Make) -> None:
    client, transport, time = make("load_table_202", "operation_succeeded")
    client.send_and_wait("POST", LOAD, {"mode": "Overwrite"})
    assert sent(transport) == [f"POST {BASE}{LOAD}", f"GET {OP_URL}"]
    assert time.sleeps == [30.0]


def test_send_and_wait_returns_a_200_without_polling(make: Make) -> None:
    client, transport, time = make(fx("load_table_202", status=200))
    client.send_and_wait("POST", LOAD, {})
    assert (len(transport.received), time.sleeps) == (1, [])


def test_a_failed_operation_raises_its_error(make: Make) -> None:
    client, _, _ = make("lakehouse_create_202", "operation_failed")
    with pytest.raises(FabricApiError, match="The operation failed") as raised:
        client.send_for_result("POST", CREATE, {})
    assert raised.value.error_code == "ExampleFailure"


def test_a_wait_past_the_timeout_raises(make: Make) -> None:
    client, _, time = make(
        "load_table_202", "operation_running", "operation_running", poll_timeout_s=50
    )
    with pytest.raises(FabricApiError, match="timed out"):
        client.send_and_wait("POST", LOAD, {})
    assert time.sleeps == [30.0, 20.0]


@pytest.mark.parametrize(
    "bad",
    [
        fx("workspace_get", body={"id": WS}),
        fx("workspace_get", body=None),
        fx("workspace_get", body=[WS]),
    ],
)
def test_a_malformed_body_raises(make: Make, bad: Fixture) -> None:
    client, _, _ = make(bad)
    with pytest.raises(FabricApiError, match="malformed Thing"):
        get_thing(client)


def test_a_malformed_operation_raises(make: Make) -> None:
    client, _, _ = make("load_table_202", fx("operation_running", body={"x": 1}))
    with pytest.raises(FabricApiError, match="malformed Operation"):
        client.send_and_wait("POST", LOAD, {})


def test_an_empty_transport_fails_on_any_request(make: Make) -> None:
    client, _, _ = make()
    with pytest.raises(UnrecordedRequestError):
        get_thing(client)


class FailingCredential:
    def __init__(self, error: AzureError) -> None:
        self.error = error

    def get_token(self, *scopes: str, **kwargs: object) -> AccessToken:
        raise self.error


@pytest.mark.parametrize(
    "error",
    [
        ClientAuthenticationError("no login"),
        ServiceRequestError("no route"),
        HttpResponseError("bad"),
    ],
)
def test_azure_core_errors_are_wrapped(error: AzureError) -> None:
    auth = AzureAuth(credential=FailingCredential(error), transport=ReplayTransport([]))
    client = FabricClient(auth, Pacing(FakeTime().sleep, retry_total=0))
    with pytest.raises(FabricApiError) as raised:
        get_thing(client)
    assert raised.value.__cause__ is error
