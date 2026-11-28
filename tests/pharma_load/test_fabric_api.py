"""The Fabric REST transport, driven over recorded responses.

Rules:

- Every request goes through one azure-core pipeline to
  ``https://api.fabric.microsoft.com/v1`` with a bearer token for exactly the
  Fabric scope. Retries and operation polls sleep through the injected
  ``sleep``. A URL that does not start with ``FABRIC_API/``, such as a
  ``continuationUri`` on another host, raises before any request, so the
  token never leaves Fabric.
- A GET is retried on a server error. A POST or PATCH is retried only on a
  429, with or without ``Retry-After``, since a retried create can run twice.
- ``Retry-After`` counts only as whole seconds, the form Learn documents.
  Any other value, such as ``soon``, ``1.5`` or an HTTP date, waits
  ``default_poll_s``, and so does a 429 with no ``Retry-After``. A retry
  waits at most the policy's ``retry_backoff_max``, and a poll never waits
  past ``poll_timeout_s`` or less than 0.
- ``list_all`` follows ``continuationUri`` until a page has none or an empty
  one. A page with a ``continuationToken`` but no ``continuationUri`` raises,
  and so does a ``continuationUri`` already fetched.
- A 202 is polled at ``FABRIC_API/operations/`` plus its ``x-ms-operation-id``,
  never at its ``Location``. Each poll waits its ``Retry-After`` first, or
  ``default_poll_s`` when there is none, and never past ``poll_timeout_s``.
  A 202 with no ``x-ms-operation-id`` raises. ``Succeeded`` ends the wait.
  ``send_for_result`` then reads ``/result``, and ``send_and_wait`` reads
  nothing more. ``Failed`` raises with the operation's error. A wait past
  ``poll_timeout_s`` raises. A 200 or 201 is returned as it is, with no poll.
- Any status of 400 or more raises ``FabricApiError`` with the HTTP status
  and the Fabric ``errorCode``, or no code when the body is empty or not
  JSON. A 404 raises ``FabricNotFoundError`` and a 409 raises
  ``FabricConflictError``. An azure-core error never leaks, and its text is
  ``azure_reason``.
- ``reworded`` returns a new error saying the new message, with the same
  type, status, error code and every attribute, and leaves the original as
  it was. It never calls the constructor, so a subclass whose constructor
  takes other arguments rewords too.
- ``parse`` raises on a body that does not fit its model. ``one_named``
  returns the one exact match and raises for two or more. With no exact
  match, a name that differs only in case raises and lists every such name,
  sorted, with "differs" for one name and "differ" for two or more. No
  match in any case returns None. An exact match wins over names that
  differ only in case. Two exact matches raise ``FabricDuplicateNameError``
  with ``what``, ``name`` and ``count``. A case-only match raises
  ``FabricCaseOnlyNameError`` with ``what``, ``name`` and the sorted tuple
  ``case_matches``. Both have status None, since no request failed.
"""

from __future__ import annotations

import io
from collections.abc import Iterator

import pytest
import requests
from azure.core.credentials import AccessToken
from azure.core.exceptions import (
    AzureError,
    ClientAuthenticationError,
    HttpResponseError,
    ServiceRequestError,
)
from azure.core.pipeline.transport import RequestsTransport
from requests.adapters import BaseAdapter
from urllib3 import HTTPResponse

from pharma_load.azure_auth import AzureAuth
from pharma_load.azure_errors import azure_reason
from pharma_load.fabric_api import (
    FABRIC_SCOPE,
    FabricApiError,
    FabricCaseOnlyNameError,
    FabricClient,
    FabricConflictError,
    FabricDuplicateNameError,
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
from .fabric_replay import (
    BASE,
    LH,
    OP_URL,
    WS,
    WS2,
    FakeTime,
    Make,
    body,
    error_fx,
    fx,
    replay,
    sent,
)


@pytest.fixture
def make() -> Iterator[Make]:
    with replay() as build:
        yield build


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


class CountedError(FabricApiError):
    """A subclass whose constructor does not take a message."""

    def __init__(self, what: str, count: int) -> None:
        super().__init__(f"{count} {what}")
        self.what = what
        self.count = count


def test_reworded_keeps_the_type_status_and_code() -> None:
    error = FabricNotFoundError("gone", status=404, error_code="WorkspaceNotFound")
    new = error.reworded("Find Fabric workspace ws failed: gone")
    assert type(new) is FabricNotFoundError
    assert new is not error
    assert (str(new), new.args, new.status, new.error_code) == (
        "Find Fabric workspace ws failed: gone",
        ("Find Fabric workspace ws failed: gone",),
        404,
        "WorkspaceNotFound",
    )
    assert (str(error), error.status) == ("gone", 404)


def test_reworded_copies_a_subclass_with_its_own_constructor() -> None:
    error = CountedError("things", 2)
    new = error.reworded("2 things. Set the id.")
    assert type(new) is CountedError
    assert (str(new), new.what, new.count, new.status, new.error_code) == (
        "2 things. Set the id.",
        "things",
        2,
        None,
        None,
    )
    assert str(error) == "2 things"
    new.count = 3
    assert error.count == 2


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
    with pytest.raises(FabricDuplicateNameError) as raised:
        one_named(things, "dup-ws", "things")
    error = raised.value
    assert (str(error), error.what, error.name, error.count, error.status) == (
        "2 things named 'dup-ws'",
        "things",
        "dup-ws",
        2,
        None,
    )


def named(*names: str) -> list[Thing]:
    return [
        Thing.model_validate({"id": f"id-{i}", "displayName": name})
        for i, name in enumerate(names)
    ]


def test_a_name_that_differs_only_in_case_raises(make: Make) -> None:
    client, _, _ = make("workspaces_list", "workspaces_list_page2")
    things = client.list_all(Page[Thing], "/workspaces")
    with pytest.raises(FabricCaseOnlyNameError) as raised:
        one_named(things, "Other-WS", "things")
    error = raised.value
    assert str(error) == (
        "no things named exactly 'Other-WS'; 'other-ws' differs only in case"
    )
    assert (error.what, error.name, error.case_matches, error.status) == (
        "things",
        "Other-WS",
        ("other-ws",),
        None,
    )


def test_every_case_only_match_is_listed_sorted() -> None:
    with pytest.raises(FabricCaseOnlyNameError) as raised:
        one_named(named("ab", "AB", "other", "Ab"), "aB", "things")
    assert str(raised.value) == (
        "no things named exactly 'aB'; 'AB', 'Ab', 'ab' differ only in case"
    )
    assert raised.value.case_matches == ("AB", "Ab", "ab")


@pytest.mark.parametrize(
    ("names", "listed"),
    [
        (("ab",), "'ab' differs"),
        (("ab", "AB"), "'AB', 'ab' differ"),
        (("ab", "AB", "Ab"), "'AB', 'Ab', 'ab' differ"),
    ],
    ids=["one", "two", "three"],
)
def test_the_verb_agrees_with_the_count(names: tuple[str, ...], listed: str) -> None:
    with pytest.raises(FabricCaseOnlyNameError) as raised:
        one_named(named(*names), "aB", "things")
    assert str(raised.value) == (f"no things named exactly 'aB'; {listed} only in case")


@pytest.mark.parametrize(
    "names", [("Example-WS", "example-ws"), ("example-ws", "Example-WS")]
)
def test_an_exact_match_wins_over_a_case_only_match(names: tuple[str, str]) -> None:
    found = one_named(named(*names), "example-ws", "things")
    assert found is not None
    assert (found.id, found.display_name) == (
        f"id-{names.index('example-ws')}",
        "example-ws",
    )


def test_one_named_reads_a_one_pass_iterable() -> None:
    # A generator can be read only once, and the case check still sees it.
    with pytest.raises(FabricCaseOnlyNameError) as raised:
        one_named(iter(named("Example-WS")), "example-ws", "things")
    assert raised.value.case_matches == ("Example-WS",)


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
    assert str(raised.value) == f"GET {BASE}/workspaces/{WS} failed: {error.message}"


def test_a_wrapped_error_reads_as_azure_reason(make: Make) -> None:
    error_body = {"error": {"code": "TokenExpired", "message": "Sign in."}}
    client, _, _ = make(fx("workspace_get", body=error_body))
    error = HttpResponseError(response=client.send("GET", f"/workspaces/{WS}"))
    auth = AzureAuth(credential=FailingCredential(error), transport=ReplayTransport([]))
    failing = FabricClient(auth, Pacing(FakeTime().sleep, retry_total=0))
    with pytest.raises(FabricApiError) as raised:
        get_thing(failing)
    assert str(raised.value).endswith(" failed: TokenExpired: Sign in.")
    assert azure_reason(error) == "TokenExpired: Sign in." != str(error)


class RecordingCredential(StaticCredential):
    def __init__(self) -> None:
        self.scopes: list[tuple[str, ...]] = []

    def get_token(self, *scopes: str, **kwargs: object) -> AccessToken:
        self.scopes.append(scopes)
        return super().get_token(*scopes)


def test_the_token_is_asked_for_the_fabric_scope_only() -> None:
    credential = RecordingCredential()
    auth = AzureAuth(
        credential=credential, transport=ReplayTransport([fx("workspace_get")])
    )
    get_thing(FabricClient(auth, Pacing(FakeTime().sleep)))
    assert credential.scopes == [(FABRIC_SCOPE,)]


DONE = {"id": LH, "displayName": "example_lh"}


def create_fx(
    status: int,
    headers: dict[str, str] | None = None,
    drop: tuple[str, ...] = (),
) -> Fixture:
    return fx(
        "lakehouse_create_202", status=status, body=None, headers=headers, drop=drop
    )


NO_RETRY_AFTER = ("Retry-After",)


@pytest.mark.parametrize(
    "failed",
    [
        create_fx(500, drop=NO_RETRY_AFTER),
        create_fx(503, {"Retry-After": "7"}),
        Fixture.model_validate(
            {
                **create_fx(500, drop=NO_RETRY_AFTER).model_dump(mode="json"),
                "request": {"method": "PATCH", "url": f"{BASE}/workspaces/{WS}"},
            }
        ),
    ],
)
def test_a_post_or_patch_is_not_retried_on_a_server_error(
    make: Make, failed: Fixture
) -> None:
    """The 201 a retry would get is recorded, so only the guard stops it."""
    created = {"status": 201, "body": DONE}
    then = Fixture.model_validate(
        {**failed.model_dump(mode="json"), "response": created}
    )
    client, transport, time = make(failed, then, retry_total=3, unused_ok=True)
    method, path = failed.request.method, failed.request.url.removeprefix(BASE)
    with pytest.raises(FabricApiError) as raised:
        client.send(method, path, {})
    assert (raised.value.status, len(transport.received)) == (failed.response.status, 1)
    assert time.sleeps == []


def test_a_throttled_post_is_retried(make: Make) -> None:
    throttled = create_fx(429, {"Retry-After": "7"})
    done = fx("lakehouse_create_202", status=201, body=DONE)
    client, transport, time = make(throttled, done, retry_total=3)
    assert parse(Thing, client.send_for_result("POST", CREATE, {})).id == LH
    assert (len(transport.received), time.sleeps) == (2, [7.0])


def test_a_throttled_post_with_no_retry_after_waits_the_default(make: Make) -> None:
    throttled = create_fx(429, drop=NO_RETRY_AFTER)
    done = fx("lakehouse_create_202", status=201, body=DONE)
    client, transport, time = make(throttled, done, retry_total=3)
    assert parse(Thing, client.send_for_result("POST", CREATE, {})).id == LH
    assert (len(transport.received), time.sleeps) == (2, [5.0])


def test_a_throttled_get_with_no_retry_after_waits_the_default(make: Make) -> None:
    throttled = fx("workspace_get", status=429, body=None)
    client, transport, time = make(throttled, "workspace_get", retry_total=3)
    assert get_thing(client).id == WS
    assert (len(transport.received), time.sleeps) == (2, [5.0])


def test_a_get_is_retried_on_a_server_error(make: Make) -> None:
    failed = fx("workspace_get", status=500, body=None)
    client, transport, _ = make(failed, "workspace_get", retry_total=3)
    assert get_thing(client).id == WS
    assert len(transport.received) == 2


def test_a_retry_waits_at_most_the_backoff_max(make: Make) -> None:
    throttled = fx(
        "workspace_get", status=429, body=None, headers={"Retry-After": "7200"}
    )
    client, _, time = make(throttled, "workspace_get", retry_total=1)
    get_thing(client)
    assert time.sleeps == [120.0]


BAD_RETRY_AFTER = ["soon", "Fri, 01 Jan 2100 00:00:00 GMT", "1.5", "-1", "nan"]


@pytest.mark.parametrize("after", BAD_RETRY_AFTER)
def test_a_retry_with_a_bad_retry_after_waits_the_default(
    make: Make, after: str
) -> None:
    busy = fx("workspace_get", status=503, body=None, headers={"Retry-After": after})
    client, _, time = make(busy, "workspace_get", retry_total=1)
    get_thing(client)
    assert time.sleeps == [5.0]


@pytest.mark.parametrize("after", BAD_RETRY_AFTER)
def test_a_poll_with_a_bad_retry_after_waits_the_default(
    make: Make, after: str
) -> None:
    accepted = fx("load_table_202", headers={"Retry-After": after})
    client, _, time = make(accepted, "operation_succeeded")
    client.send_and_wait("POST", LOAD, {})
    assert time.sleeps == [5.0]


def test_a_202_with_no_retry_after_waits_the_default(make: Make) -> None:
    accepted = fx("load_table_202", drop=("Retry-After",))
    client, _, time = make(accepted, "operation_succeeded")
    client.send_and_wait("POST", LOAD, {})
    assert time.sleeps == [5.0]


def test_a_poll_never_sleeps_past_the_timeout(make: Make) -> None:
    accepted = fx("load_table_202", headers={"Retry-After": "7200"})
    client, _, time = make(accepted, "operation_running", poll_timeout_s=60)
    with pytest.raises(FabricApiError, match="timed out"):
        client.send_and_wait("POST", LOAD, {})
    assert time.sleeps == [60.0]


def test_a_poll_past_the_deadline_sleeps_0_then_times_out() -> None:
    """The clock passes the deadline between the check and the next sleep."""
    clock = iter([0.0, 0.0, 29.99999, 30.00001])
    last = [0.0]

    def now() -> float:
        last[0] = next(clock, last[0])
        return last[0]

    sleeps: list[float] = []

    def sleep(seconds: float) -> None:
        if seconds < 0:
            raise ValueError("sleep length must be non-negative")
        sleeps.append(seconds)

    fixtures = [fx("load_table_202"), fx("operation_running"), fx("operation_running")]
    transport = ReplayTransport(fixtures)
    auth = AzureAuth(credential=StaticCredential(), transport=transport)
    client = FabricClient(auth, Pacing(sleep, now, retry_total=0, poll_timeout_s=30))
    with pytest.raises(FabricApiError, match="timed out"):
        client.send_and_wait("POST", LOAD, {})
    assert sleeps == [30.0, 0.0]
    transport.assert_all_used()


def test_a_202_with_no_operation_id_raises(make: Make) -> None:
    client, _, _ = make(fx("load_table_202", drop=("x-ms-operation-id",)))
    with pytest.raises(FabricApiError, match="no x-ms-operation-id"):
        client.send_and_wait("POST", LOAD, {})


def page_1(**changes: object) -> Fixture:
    page = load_fixture("fabric", "workspaces_list").response.body
    assert isinstance(page, dict)
    return fx("workspaces_list", body={**page, **changes})


def test_an_empty_continuation_uri_ends_the_list(make: Make) -> None:
    client, transport, _ = make(page_1(continuationToken="", continuationUri=""))
    assert len(client.list_all(Page[Thing], "/workspaces")) == 2
    assert len(transport.received) == 1


def test_a_continuation_uri_already_fetched_raises(make: Make) -> None:
    again = load_fixture("fabric", "workspaces_list_page2")
    loop = fx(
        "workspaces_list_page2",
        body={"value": [], "continuationUri": again.request.url},
    )
    client, _, _ = make("workspaces_list", loop)
    with pytest.raises(FabricApiError, match="already fetched"):
        client.list_all(Page[Thing], "/workspaces")


EVIL = [
    "https://evil.example/v1/operations/1",
    "https://api.fabric.microsoft.com.evil.example/v1/operations/1",
    "https://wabi-west-us-redirect.analysis.windows.net/v1/operations/1",
]


@pytest.mark.parametrize("evil", EVIL)
def test_a_location_off_the_fabric_api_is_never_polled(make: Make, evil: str) -> None:
    accepted = fx("load_table_202", headers={"Location": evil})
    client, transport, _ = make(accepted, "operation_succeeded")
    client.send_and_wait("POST", LOAD, {})
    assert all(r.url.startswith(f"{BASE}/") for r in transport.received)


@pytest.mark.parametrize("evil", EVIL)
def test_a_continuation_uri_off_the_fabric_api_is_never_fetched(
    make: Make, evil: str
) -> None:
    client, transport, _ = make(page_1(continuationUri=evil))
    with pytest.raises(FabricApiError, match="not under"):
        client.list_all(Page[Thing], "/workspaces")
    assert len(transport.received) == 1


class _HtmlAdapter(BaseAdapter):
    """Answers every request with a 502 HTML page, which replay cannot serve."""

    def send(  # type: ignore[override]
        self, request: requests.PreparedRequest, **kwargs: object
    ) -> requests.Response:
        page = b"<html><body>Bad Gateway</body></html>"
        headers = {"Content-Type": "text/html", "Content-Length": str(len(page))}
        response = requests.Response()
        response.status_code, response.reason = 502, "Bad Gateway"
        response.headers = requests.structures.CaseInsensitiveDict(headers)
        response.raw = HTTPResponse(
            body=io.BytesIO(page), headers=headers, status=502, preload_content=False
        )
        response.url, response.request = request.url or "", request
        return response

    def close(self) -> None:
        """Nothing to release."""


def html_transport() -> RequestsTransport:
    session = requests.Session()
    session.mount("https://", _HtmlAdapter())
    return RequestsTransport(session=session, session_owner=False)


@pytest.mark.parametrize("source", ["empty", "html"])
def test_an_error_body_that_is_not_fabric_json_still_raises(
    make: Make, source: str
) -> None:
    if source == "empty":
        client, _, _ = make(fx("workspace_get", status=502, body=None))
    else:
        auth = AzureAuth(credential=StaticCredential(), transport=html_transport())
        client = FabricClient(auth, Pacing(FakeTime().sleep, retry_total=0))
    with pytest.raises(FabricApiError) as raised:
        get_thing(client)
    assert (raised.value.status, raised.value.error_code) == (502, None)
    assert str(raised.value) == f"GET {BASE}/workspaces/{WS} returned 502"
