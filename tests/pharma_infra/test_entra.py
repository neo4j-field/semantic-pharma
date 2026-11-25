"""The typed Microsoft Graph wrapper, replayed from Microsoft Learn examples."""

from __future__ import annotations

import json
import logging
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime
from types import TracebackType
from urllib.parse import parse_qsl, urlsplit

import httpx
import pytest
from azure.core import PipelineClient
from azure.core.credentials import AccessToken
from azure.core.exceptions import ClientAuthenticationError
from azure.core.rest import HttpRequest, HttpResponse
from kiota_abstractions.api_error import APIError
from pydantic import JsonValue

from pharma_infra.core.context import Context, InfraError
from pharma_infra.fabric import entra
from pharma_infra.fabric.entra import App, Entra, Group, ServicePrincipal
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

GRAPH = "https://graph.microsoft.com/v1.0"
TENANT, ME, OTHER, THIRD = (
    f"00000000-0000-0000-0000-0000000000{n}" for n in ("e1", "a1", "a2", "a3")
)
APP_ID, APP_OBJ = (
    "00000000-0000-0000-0000-0000000000b1",
    "00000000-0000-0000-0000-0000000000b2",
)
SP, GROUP = (
    "00000000-0000-0000-0000-0000000000c1",
    "00000000-0000-0000-0000-0000000000d1",
)
ADDED_TEXT = "fake-secret-text-not-real-0000"
ADDED_KEY = "00000000-0000-0000-0000-0000000000f1"
ADDED_END = datetime(2026, 12, 31, tzinfo=UTC)
ADD_PASSWORD = f"POST /applications/{APP_OBJ}/addPassword"
END = datetime(2026, 12, 24, tzinfo=UTC)
PASSWORDS = f"{GRAPH}/applications(appId='{APP_ID}')?$select=passwordCredentials"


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


@pytest.fixture
def replay(make_ctx: ContextFactory) -> Iterator[tuple[Entra, GraphReplay]]:
    """Add fixtures to ``replay[1].unused``; each must be requested by the end."""
    served = GraphReplay([])
    yield Entra(graph_ctx(make_ctx, httpx.MockTransport(served))), served
    served.assert_all_used()


def at(fixture: Fixture, method: str, url: str) -> Fixture:
    """The fixture's response, recorded for another request."""
    request = RecordedRequest(method=method, url=url)
    return fixture.model_copy(update={"request": request})


def serve(served: GraphReplay, *items: str | Fixture) -> None:
    served.unused += [
        load_fixture("graph", i) if isinstance(i, str) else i for i in items
    ]


def test_replay_matches_scheme_host_and_blank_values() -> None:
    me = load_fixture("graph", "me")
    blank = at(me, "GET", f"{GRAPH}/me?$select=")
    served = GraphReplay([at(me, "GET", "https://graph.microsoft.us/v1.0/me"), blank])
    with pytest.raises(UnrecordedRequestError):
        served(httpx.Request("GET", f"{GRAPH}/me"))
    with pytest.raises(UnrecordedRequestError):
        served(httpx.Request("GET", f"{GRAPH}/me?$select=id"))
    assert served(httpx.Request("GET", f"{GRAPH}/me?$select=")).status_code == 200
    with pytest.raises(AssertionError, match=r"graph\.microsoft\.us"):
        served.assert_all_used()


def test_replay_drops_the_wire_headers() -> None:
    me = load_fixture("graph", "me")
    wire = {"Content-Encoding": "gzip", "Content-Length": "1"}
    response = me.response.model_copy(
        update={"headers": {**me.response.headers, **wire}}
    )
    served = GraphReplay([me.model_copy(update={"response": response})])
    replayed = served(httpx.Request("GET", f"{GRAPH}/me"))
    assert "content-encoding" not in replayed.headers
    assert replayed.headers["content-length"] == str(len(replayed.content))
    assert replayed.json()["id"] == ME


def test_me_returns_the_signed_in_object_id(replay: tuple[Entra, GraphReplay]) -> None:
    graph, served = replay
    serve(served, "me")
    assert graph.me() == ME
    assert [(s.method, s.path) for s in served.sent] == [("GET", "/v1.0/me")]


def test_owner_lists_follow_every_next_link(replay: tuple[Entra, GraphReplay]) -> None:
    graph, served = replay
    serve(served, "app_owners", "app_owners_page2", "app_owners_page3", "group_owners")
    assert graph.app_owners(APP_OBJ) == frozenset({ME, OTHER, THIRD})
    assert graph.group_owners(GROUP) == frozenset({ME, OTHER})
    assert [s.query for s in served.sent[:3]] == [
        {},
        {"$skiptoken": "fake-page-2"},
        {"$skiptoken": "fake-page-3"},
    ]
    assert served.sent[3].path == f"/v1.0/groups/{GROUP}/owners"


def test_lookups_filter_by_name_and_app_id(replay: tuple[Entra, GraphReplay]) -> None:
    graph, served = replay
    serve(served, "applications_by_name", "groups_by_name", "service_principals_by_app")
    assert graph.find_app("pharma-analyst") == App(APP_ID, APP_OBJ)
    assert graph.find_group("pharma-fabric-sps") == Group(GROUP)
    assert graph.find_service_principal(APP_ID) == ServicePrincipal(SP)
    assert [s.query["$filter"] for s in served.sent] == [
        "displayName eq 'pharma-analyst'",
        "displayName eq 'pharma-fabric-sps'",
        f"appId eq '{APP_ID}'",
    ]


def test_lookup_returns_none_on_empty_and_escapes_quotes(
    replay: tuple[Entra, GraphReplay],
) -> None:
    graph, served = replay
    serve(served, "applications_none")
    assert graph.find_app("pharma-auditor's") is None


def test_lookup_raises_on_two_matches(replay: tuple[Entra, GraphReplay]) -> None:
    graph, served = replay
    serve(served, "applications_duplicate")
    with pytest.raises(InfraError, match="2 matches"):
        graph.find_app("pharma-analyst")


def test_tenant_and_membership(replay: tuple[Entra, GraphReplay]) -> None:
    graph, served = replay
    serve(served, "organization", "check_member_groups", "check_member_groups")
    assert graph.tenant_id() == TENANT
    assert graph.is_member(SP, GROUP) is True
    assert graph.is_member(SP, OTHER) is False
    check = served.sent[1]
    assert (check.method, check.path) == (
        "POST",
        f"/v1.0/directoryObjects/{SP}/checkMemberGroups",
    )
    assert check.body == {"groupIds": [GROUP]}


@pytest.mark.parametrize(
    ("name", "count"), [("organization_none", 0), ("organization_two", 2)]
)
def test_tenant_id_needs_exactly_one_org(
    replay: tuple[Entra, GraphReplay], name: str, count: int
) -> None:
    graph, served = replay
    serve(served, name)
    with pytest.raises(InfraError, match=f"returned {count} tenants; expected one"):
        graph.tenant_id()


def test_missing_collection_value_raises_with_the_label(
    replay: tuple[Entra, GraphReplay],
) -> None:
    graph, served = replay
    serve(served, "organization_no_value")
    with pytest.raises(InfraError) as raised:
        graph.tenant_id()
    assert str(raised.value) == "GET /organization returned no value"


def test_password_expiries_select_by_app_id(replay: tuple[Entra, GraphReplay]) -> None:
    graph, served = replay
    serve(served, "application_passwords", "error_404")
    assert graph.password_expiries(APP_ID) == (END, datetime(2027, 1, 23, tzinfo=UTC))
    assert graph.password_expiries(APP_ID) is None
    sent = served.sent[0]
    assert sent.path == f"/v1.0/applications(appId='{APP_ID}')"
    assert sent.query == {"$select": "passwordCredentials"}


def test_password_expiries_raise_on_403(replay: tuple[Entra, GraphReplay]) -> None:
    graph, served = replay
    serve(served, at(load_fixture("graph", "error_403"), "GET", PASSWORDS))
    with pytest.raises(InfraError, match="403 Authorization_RequestDenied"):
        graph.password_expiries(APP_ID)


def test_password_expiries_raise_on_a_bad_date(
    replay: tuple[Entra, GraphReplay],
) -> None:
    graph, served = replay
    serve(served, "application_passwords_bad_date")
    with pytest.raises(InfraError, match="passwordCredentials failed") as raised:
        graph.password_expiries(APP_ID)
    assert isinstance(raised.value.__cause__, ValueError)


@pytest.mark.parametrize(
    ("name", "reason"),
    [
        (
            "error_403",
            "403 Authorization_RequestDenied: "
            "Insufficient privileges to complete the operation.",
        ),
        ("error_500", "500 generalException: General exception while processing."),
        ("error_403_no_code", "403: ODataError"),
    ],
)
def test_errors_raise_infra_error(
    replay: tuple[Entra, GraphReplay], name: str, reason: str
) -> None:
    graph, served = replay
    serve(served, name)
    with pytest.raises(InfraError) as raised:
        graph.find_group("pharma-fabric-sps")
    label = "GET /groups?$filter=displayName eq 'pharma-fabric-sps'"
    assert str(raised.value) == f"{label} failed: {reason}"
    assert isinstance(raised.value.__cause__, APIError)


def test_malformed_body_raises_infra_error(make_ctx: ContextFactory) -> None:
    def garbled(request: httpx.Request) -> httpx.Response:
        json_type = {"Content-Type": "application/json"}
        return httpx.Response(200, headers=json_type, content=b"<html>busy</html>")

    graph = Entra(graph_ctx(make_ctx, httpx.MockTransport(garbled)))
    with pytest.raises(InfraError, match="GET /me failed") as raised:
        graph.me()
    assert isinstance(raised.value.__cause__, ValueError)


def test_network_error_raises_infra_error(make_ctx: ContextFactory) -> None:
    def refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=request)

    graph = Entra(graph_ctx(make_ctx, httpx.MockTransport(refuse)))
    with pytest.raises(InfraError, match="GET /me failed") as raised:
        graph.me()
    assert isinstance(raised.value.__cause__, httpx.ConnectError)


def _token_401() -> ClientAuthenticationError:
    """A token failure whose 401 body azure-core parsed into ``.error``."""
    url = "https://login.microsoftonline.com/token"
    fixture = Fixture.model_validate(
        {
            "source": "docs",
            "doc": "https://learn.microsoft.com/en-us/graph/errors",
            "request": {"method": "POST", "url": url},
            "response": {
                "status": 401,
                "body": {
                    "error": {
                        "code": "InvalidAuthenticationToken",
                        "message": "Access token has expired or is not yet valid.",
                    }
                },
            },
        }
    )
    client: PipelineClient[HttpRequest, HttpResponse] = PipelineClient(
        url, transport=ReplayTransport([fixture])
    )
    with client:
        response = client.send_request(HttpRequest("POST", url))
        response.read()
    return ClientAuthenticationError(response=response)


@pytest.mark.parametrize(
    ("error", "reason"),
    [
        (
            ClientAuthenticationError("no token for this test"),
            "no token for this test",
        ),
        (
            _token_401(),
            "401 InvalidAuthenticationToken: "
            "Access token has expired or is not yet valid.",
        ),
    ],
)
def test_credential_failure_reads_as_the_azure_reason(
    make_ctx: ContextFactory, error: ClientAuthenticationError, reason: str
) -> None:
    class Refusing(StaticAsyncCredential):
        async def get_token(self, *scopes: str, **kwargs: object) -> AccessToken:
            raise error

    auth = AzureAuth(
        StaticCredential(),
        graph_credential=Refusing(),
        graph_transport=httpx.MockTransport(GraphReplay([])),
    )
    with pytest.raises(InfraError) as raised:
        Entra(make_ctx(azure=auth)).me()
    assert str(raised.value) == f"GET /me failed: {reason}"
    assert raised.value.__cause__ is error


def test_creates_send_the_planned_bodies(replay: tuple[Entra, GraphReplay]) -> None:
    graph, served = replay
    serve(served, "group_create", "application_create", "service_principal_create")
    assert graph.create_group("pharma-fabric-sps", "role SPs") == Group(GROUP)
    assert graph.create_app("pharma-analyst") == App(APP_ID, APP_OBJ)
    assert graph.create_service_principal(APP_ID) == ServicePrincipal(SP)
    assert [(s.method, s.path) for s in served.sent] == [
        ("POST", "/v1.0/groups"),
        ("POST", "/v1.0/applications"),
        ("POST", "/v1.0/servicePrincipals"),
    ]
    group, app, sp = (s.body for s in served.sent)
    assert isinstance(group, dict)
    assert {
        k: group[k]
        for k in (
            "displayName",
            "description",
            "mailEnabled",
            "mailNickname",
            "securityEnabled",
        )
    } == {
        "displayName": "pharma-fabric-sps",
        "description": "role SPs",
        "mailEnabled": False,
        "mailNickname": "pharma-fabric-sps",
        "securityEnabled": True,
    }
    assert isinstance(app, dict)
    assert (app["displayName"], app["signInAudience"]) == (
        "pharma-analyst",
        "AzureADMyOrg",
    )
    assert isinstance(sp, dict)
    assert sp["appId"] == APP_ID


def test_refs_and_deletes(replay: tuple[Entra, GraphReplay]) -> None:
    graph, served = replay
    calls = [
        ("POST", f"{GRAPH}/groups/{GROUP}/owners/$ref"),
        ("POST", f"{GRAPH}/groups/{GROUP}/members/$ref"),
        ("DELETE", f"{GRAPH}/applications(appId='{APP_ID}')"),
        ("DELETE", f"{GRAPH}/groups/{GROUP}"),
    ]
    serve(served, *(at(load_fixture("graph", "no_content"), m, u) for m, u in calls))
    graph.add_group_owner(GROUP, ME)
    graph.add_group_member(GROUP, SP)
    graph.delete_app(APP_ID)
    graph.delete_group(GROUP)
    assert [
        (s.method, f"{GRAPH}{s.path.removeprefix('/v1.0')}") for s in served.sent
    ] == calls
    assert [s.body for s in served.sent[:2]] == [
        {"@odata.id": f"{GRAPH}/directoryObjects/{ME}"},
        {"@odata.id": f"{GRAPH}/directoryObjects/{SP}"},
    ]
    assert not served.unused


def test_add_password_returns_the_secret_and_never_logs_it(
    replay: tuple[Entra, GraphReplay],
    capsys: pytest.CaptureFixture[str],
    caplog: pytest.LogCaptureFixture,
) -> None:
    graph, served = replay
    serve(served, "application_object_id", "add_password")
    caplog.set_level(logging.DEBUG)
    added = graph.add_password(APP_ID, "pharma-infra", END)
    assert added is not None
    assert (added.key_id, added.end, added.text) == (ADDED_KEY, ADDED_END, ADDED_TEXT)
    lookup, sent = served.sent
    assert (lookup.method, lookup.path, lookup.query) == (
        "GET",
        f"/v1.0/applications(appId='{APP_ID}')",
        {"$select": "id"},
    )
    assert (sent.method, sent.path) == (
        "POST",
        f"/v1.0/applications/{APP_OBJ}/addPassword",
    )
    assert sent.body == {
        "passwordCredential": {
            "displayName": "pharma-infra",
            "endDateTime": "2026-12-24T00:00:00+00:00",
        }
    }
    out = capsys.readouterr()
    assert ADDED_TEXT not in out.out + out.err + caplog.text + repr(added)


def _add_password_answer(**body: JsonValue) -> Fixture:
    """The addPassword fixture with ``body`` merged in; ``None`` drops a key."""
    made = load_fixture("graph", "add_password")
    assert isinstance(made.response.body, dict)
    merged = {**made.response.body, **body}
    kept = {k: v for k, v in merged.items() if v is not None}
    response = made.response.model_copy(update={"body": kept})
    return made.model_copy(update={"response": response})


@pytest.mark.parametrize("secret", [None, ""])
def test_add_password_raises_without_a_secret(
    replay: tuple[Entra, GraphReplay], secret: str | None
) -> None:
    graph, served = replay
    serve(served, "application_object_id", _add_password_answer(secretText=secret))
    with pytest.raises(InfraError) as raised:
        graph.add_password(APP_ID, "pharma-infra", END)
    assert str(raised.value) == f"{ADD_PASSWORD} returned no secretText"


def test_add_password_parse_error_hides_the_response(
    replay: tuple[Entra, GraphReplay],
) -> None:
    graph, served = replay
    bad = "not-a-date-" + ADDED_TEXT
    serve(served, "application_object_id", _add_password_answer(endDateTime=bad))
    with pytest.raises(InfraError) as raised:
        graph.add_password(APP_ID, "pharma-infra", END)
    assert str(raised.value) == (
        f"{ADD_PASSWORD} returned a response that did not parse"
    )
    assert raised.value.__cause__ is None
    assert raised.value.__suppress_context__
    assert bad not in str(raised.value)


WRITES_BY_ID: list[tuple[str, Callable[[Entra, str], object]]] = [
    ("delete_app", lambda g, v: g.delete_app(v)),
    ("delete_group", lambda g, v: g.delete_group(v)),
    ("add_group_owner group", lambda g, v: g.add_group_owner(v, ME)),
    ("add_group_owner owner", lambda g, v: g.add_group_owner(GROUP, v)),
    ("add_group_member group", lambda g, v: g.add_group_member(v, SP)),
    ("add_group_member member", lambda g, v: g.add_group_member(GROUP, v)),
    ("create_service_principal", lambda g, v: g.create_service_principal(v)),
    ("add_password", lambda g, v: g.add_password(v, "pharma-infra", END)),
]


@pytest.mark.parametrize("bad", ["", "../applications/x", f"{{{GROUP}}}"])
@pytest.mark.parametrize(
    ("name", "write"), WRITES_BY_ID, ids=[n for n, _ in WRITES_BY_ID]
)
def test_writes_refuse_an_id_that_is_not_a_guid(
    replay: tuple[Entra, GraphReplay],
    capsys: pytest.CaptureFixture[str],
    name: str,
    write: Callable[[Entra, str], object],
    bad: str,
) -> None:
    graph, served = replay
    with pytest.raises(InfraError, match=r"is not a GUID: ") as raised:
        write(graph, bad)
    assert served.sent == []
    assert repr(bad) in str(raised.value)
    assert "+ " not in capsys.readouterr().err


def test_add_password_raises_when_the_app_is_missing(
    replay: tuple[Entra, GraphReplay],
) -> None:
    graph, served = replay
    url = f"{GRAPH}/applications(appId='{APP_ID}')?$select=id"
    serve(served, at(load_fixture("graph", "error_404"), "GET", url))
    with pytest.raises(InfraError, match="failed: 404 Request_ResourceNotFound"):
        graph.add_password(APP_ID, "pharma-infra", END)
    assert [s.method for s in served.sent] == ["GET"]


def test_failed_write_raises(replay: tuple[Entra, GraphReplay]) -> None:
    graph, served = replay
    serve(served, at(load_fixture("graph", "error_403"), "POST", f"{GRAPH}/groups"))
    with pytest.raises(
        InfraError, match="POST /groups failed: 403 Authorization_RequestDenied"
    ):
        graph.create_group("pharma-fabric-sps", "role SPs")


def test_a_write_response_without_its_id_raises(
    replay: tuple[Entra, GraphReplay],
) -> None:
    graph, served = replay
    made = load_fixture("graph", "group_create")
    assert isinstance(made.response.body, dict)
    body = {k: v for k, v in made.response.body.items() if k != "id"}
    response = made.response.model_copy(update={"body": body})
    serve(served, made.model_copy(update={"response": response}))
    with pytest.raises(InfraError) as raised:
        graph.create_group("pharma-fabric-sps", "role SPs")
    assert str(raised.value) == "POST /groups returned no group id"


def test_dry_run_sends_nothing(
    make_ctx: ContextFactory, capsys: pytest.CaptureFixture[str]
) -> None:
    graph = Entra(make_ctx(dry_run=True))
    assert graph.create_group("g", "d") is None
    assert graph.create_app("a") is None
    assert graph.create_service_principal(APP_ID) is None
    assert graph.add_password(APP_ID, "pharma-infra", END) is None
    graph.add_group_owner(GROUP, ME)
    graph.add_group_member(GROUP, SP)
    graph.delete_app(APP_ID)
    graph.delete_group(GROUP)
    assert (
        graph.me(),
        graph.tenant_id(),
        graph.find_app("a"),
        graph.is_member(SP, GROUP),
        graph.app_owners(APP_OBJ),
    ) == (
        "<my-object-id>",
        "<tenant-id>",
        None,
        False,
        frozenset(),
    )
    logged = capsys.readouterr().err
    for label in (
        "POST /groups",
        "POST /applications",
        "POST /servicePrincipals",
        f"POST /groups/{GROUP}/owners/$ref",
        f"POST /groups/{GROUP}/members/$ref",
        f"DELETE /applications(appId='{APP_ID}')",
        f"GET /applications(appId='{APP_ID}')?$select=id",
        "POST /applications/<app-object-id>/addPassword",
        f"DELETE /groups/{GROUP}",
        "GET /me",
        "GET /organization",
        "GET /applications?$filter=displayName eq 'a'",
        f"POST /directoryObjects/{SP}/checkMemberGroups",
        f"GET /applications/{APP_OBJ}/owners",
    ):
        assert f"+ {label}" in logged


def test_empty_mock_transport_raises_on_any_request(make_ctx: ContextFactory) -> None:
    graph = Entra(graph_ctx(make_ctx, httpx.MockTransport(GraphReplay([]))))
    with pytest.raises(UnrecordedRequestError):
        graph.me()


def test_each_call_builds_and_closes_its_own_credential(
    make_ctx: ContextFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    made: list[Closing] = []

    class Closing(StaticAsyncCredential):
        closed = False

        def __init__(self) -> None:
            made.append(self)

        async def close(self) -> None:
            self.closed = True

    monkeypatch.setattr(entra, "DefaultAzureCredential", Closing)
    served = GraphReplay([load_fixture("graph", "me"), load_fixture("graph", "me")])
    auth = AzureAuth(StaticCredential(), graph_transport=httpx.MockTransport(served))
    graph = Entra(make_ctx(azure=auth))
    assert (graph.me(), graph.me()) == (ME, ME)
    assert len(made) == 2
    assert all(c.closed for c in made)
    served.assert_all_used()


def test_an_injected_transport_is_never_closed(make_ctx: ContextFactory) -> None:
    class Spy(httpx.MockTransport):
        closes = 0

        async def aclose(self) -> None:
            self.closes += 1

    served = GraphReplay([load_fixture("graph", "me"), load_fixture("graph", "me")])
    spy = Spy(served)
    graph = Entra(graph_ctx(make_ctx, spy))
    assert (graph.me(), graph.me()) == (ME, ME)
    assert spy.closes == 0
    served.assert_all_used()


def test_without_a_transport_each_call_closes_its_own(
    make_ctx: ContextFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    served = GraphReplay([load_fixture("graph", "me"), load_fixture("graph", "me")])
    replayed = httpx.MockTransport(served)
    built: list[Owned] = []

    class Owned(httpx.AsyncHTTPTransport):
        def __init__(self, *, http2: bool) -> None:
            super().__init__(http2=http2)
            self.http2, self.closed = http2, False
            built.append(self)

        async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
            return await replayed.handle_async_request(request)

        async def __aexit__(
            self,
            exc_type: type[BaseException] | None = None,
            exc_value: BaseException | None = None,
            traceback: TracebackType | None = None,
        ) -> None:
            self.closed = True
            await super().__aexit__(exc_type, exc_value, traceback)

    # entra builds its transport as httpx.AsyncHTTPTransport, so patch it there.
    monkeypatch.setattr(httpx, "AsyncHTTPTransport", Owned)
    auth = AzureAuth(StaticCredential(), graph_credential=StaticAsyncCredential())
    graph = Entra(make_ctx(azure=auth))
    assert (graph.me(), graph.me()) == (ME, ME)
    assert [(t.http2, t.closed) for t in built] == [(True, True), (True, True)]
    served.assert_all_used()
