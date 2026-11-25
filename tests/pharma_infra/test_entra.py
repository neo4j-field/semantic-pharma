"""The typed Microsoft Graph wrapper, replayed from Microsoft Learn examples."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import UTC, datetime
from urllib.parse import parse_qsl, unquote, urlsplit

import httpx
import pytest
from azure.core.credentials import AccessToken
from azure.core.exceptions import ClientAuthenticationError
from kiota_abstractions.api_error import APIError
from msgraph_core import GraphClientFactory  # type: ignore[import-untyped]
from pydantic import JsonValue

from pharma_infra.core.context import Context, InfraError
from pharma_infra.fabric import entra
from pharma_infra.fabric.entra import App, Entra, Group, ServicePrincipal
from pharma_load.azure_auth import AzureAuth

from ..azure_replay import (
    Fixture,
    ReplayTransport,
    StaticAsyncCredential,
    StaticCredential,
    UnrecordedRequestError,
    load_fixture,
)
from .conftest import ContextFactory

TENANT, ME, OTHER = (
    f"00000000-0000-0000-0000-0000000000{n}" for n in ("e1", "a1", "a2")
)
APP_ID, APP_OBJ = (
    "00000000-0000-0000-0000-0000000000b1",
    "00000000-0000-0000-0000-0000000000b2",
)
SP, GROUP = (
    "00000000-0000-0000-0000-0000000000c1",
    "00000000-0000-0000-0000-0000000000d1",
)
END = datetime(2026, 12, 24, tzinfo=UTC)


@dataclass(frozen=True)
class Sent:
    method: str
    path: str
    query: dict[str, str]
    body: JsonValue


def _key(method: str, url: str) -> tuple[str, str, tuple[tuple[str, str], ...]]:
    parts = urlsplit(url)
    return method.upper(), unquote(parts.path), tuple(sorted(parse_qsl(parts.query)))


@dataclass
class GraphReplay:
    """Serves each fixture once, matching method, decoded path and query pairs."""

    unused: list[Fixture]
    sent: list[Sent] = field(default_factory=list)

    def __call__(self, request: httpx.Request) -> httpx.Response:
        method, path, query = _key(request.method, str(request.url))
        body = json.loads(request.content) if request.content else None
        self.sent.append(Sent(method, path, dict(query), body))
        for index, fixture in enumerate(self.unused):
            if _key(fixture.request.method, fixture.request.url) == (
                method,
                path,
                query,
            ):
                del self.unused[index]
                response = fixture.response
                status = int(response.status)
                if response.body is None:
                    return httpx.Response(status)
                return httpx.Response(
                    status, headers=response.headers, json=response.body
                )
        raise UnrecordedRequestError(f"no recorded response for {method} {request.url}")


def graph_ctx(make_ctx: ContextFactory, transport: httpx.AsyncBaseTransport) -> Context:
    auth = AzureAuth(
        StaticCredential(),
        ReplayTransport([]),
        graph_credential=StaticAsyncCredential(),
        graph_transport=transport,
    )
    return make_ctx(azure=auth)


@pytest.fixture
def replay(make_ctx: ContextFactory) -> tuple[Entra, GraphReplay]:
    """Add fixtures to ``replay[1].unused``; nothing else is answered."""
    served = GraphReplay([])
    return Entra(graph_ctx(make_ctx, httpx.MockTransport(served))), served


def serve(served: GraphReplay, *items: str | Fixture) -> None:
    served.unused += [
        load_fixture("graph", i) if isinstance(i, str) else i for i in items
    ]


def test_me_returns_the_signed_in_object_id(replay: tuple[Entra, GraphReplay]) -> None:
    graph, served = replay
    serve(served, "me")
    assert graph.me() == ME
    assert [(s.method, s.path) for s in served.sent] == [("GET", "/v1.0/me")]


def test_owner_lists_follow_every_next_link(replay: tuple[Entra, GraphReplay]) -> None:
    graph, served = replay
    serve(served, "app_owners", "app_owners_page2", "group_owners")
    assert graph.app_owners(APP_OBJ) == frozenset({ME, OTHER})
    assert graph.group_owners(GROUP) == frozenset({ME, OTHER})
    assert [s.query for s in served.sent[:2]] == [{}, {"$skiptoken": "fake-page-2"}]
    assert served.sent[2].path == f"/v1.0/groups/{GROUP}/owners"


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


def test_password_expiries_select_by_app_id(replay: tuple[Entra, GraphReplay]) -> None:
    graph, served = replay
    serve(served, "application_passwords", "error_404")
    assert graph.password_expiries(APP_ID) == (END, datetime(2027, 1, 23, tzinfo=UTC))
    assert graph.password_expiries(APP_ID) is None
    sent = served.sent[0]
    assert sent.path == f"/v1.0/applications(appId='{APP_ID}')"
    assert sent.query == {"$select": "passwordCredentials"}


@pytest.mark.parametrize(
    ("name", "reason"),
    [
        ("error_403", "403 Authorization_RequestDenied"),
        ("error_500", "500 generalException"),
    ],
)
def test_errors_raise_infra_error(
    replay: tuple[Entra, GraphReplay], name: str, reason: str
) -> None:
    graph, served = replay
    serve(served, name)
    with pytest.raises(InfraError, match=reason) as raised:
        graph.find_group("pharma-fabric-sps")
    assert isinstance(raised.value.__cause__, APIError)


def test_network_error_raises_infra_error(make_ctx: ContextFactory) -> None:
    def refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=request)

    graph = Entra(graph_ctx(make_ctx, httpx.MockTransport(refuse)))
    with pytest.raises(InfraError, match="GET /me failed") as raised:
        graph.me()
    assert isinstance(raised.value.__cause__, httpx.ConnectError)


def test_credential_failure_reads_as_the_azure_reason(
    make_ctx: ContextFactory,
) -> None:
    class Refusing(StaticAsyncCredential):
        async def get_token(self, *scopes: str, **kwargs: object) -> AccessToken:
            raise ClientAuthenticationError("no token for this test")

    auth = AzureAuth(
        StaticCredential(),
        graph_credential=Refusing(),
        graph_transport=httpx.MockTransport(GraphReplay([])),
    )
    with pytest.raises(InfraError) as raised:
        Entra(make_ctx(azure=auth)).me()
    assert str(raised.value) == "GET /me failed: no token for this test"
    assert isinstance(raised.value.__cause__, ClientAuthenticationError)


def test_dry_run_sends_nothing(
    make_ctx: ContextFactory, capsys: pytest.CaptureFixture[str]
) -> None:
    graph = Entra(make_ctx(dry_run=True))
    assert (
        graph.me(),
        graph.tenant_id(),
        graph.find_app("a"),
        graph.is_member(SP, GROUP),
    ) == (
        "<my-object-id>",
        "<tenant-id>",
        None,
        False,
    )
    logged = capsys.readouterr().err
    for label in (
        "GET /me",
        "GET /organization",
        "GET /applications?$filter=displayName eq 'a'",
        f"POST /directoryObjects/{SP}/checkMemberGroups",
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


def test_without_a_transport_msgraph_core_builds_the_client(
    make_ctx: ContextFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    """With no Graph transport, ``client=None`` lets msgraph-core build its own."""
    given: list[httpx.AsyncClient | None] = []
    built: list[httpx.AsyncClient] = []
    build = GraphClientFactory.create_with_default_middleware
    served = GraphReplay([load_fixture("graph", "me")])

    def spy(*, client: httpx.AsyncClient | None, options: object) -> httpx.AsyncClient:
        given.append(client)
        replayed = httpx.AsyncClient(transport=httpx.MockTransport(served))
        built.append(build(client=replayed, options=options))
        return built[-1]

    monkeypatch.setattr(GraphClientFactory, "create_with_default_middleware", spy)
    auth = AzureAuth(StaticCredential(), graph_credential=StaticAsyncCredential())
    assert Entra(make_ctx(azure=auth)).me() == ME
    assert given == [None]
    assert all(c.is_closed for c in built)
