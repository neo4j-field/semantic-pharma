"""The Azure credential, the ``Context.azure()`` hook and the replay transport.

Rules:

- ``azure_auth`` builds a ``DefaultAzureCredential`` and passes both
  transports through unchanged. It fetches no token.
- ``Context.azure()`` calls ``make_azure`` only on first use, once, with
  ``ctx.env``.
- ``ReplayTransport`` serves recorded responses through a real azure-core
  pipeline, in order for the same method and URL. Any other request fails
  and names the method and URL. ``assert_all_used`` fails while a recorded
  response is unused. Query strings match as unordered pairs, and
  ``api-version`` is compared only when the fixture names it. A request
  that differs only by method, scheme, host, path or a blank query value
  fails.
- Replay serves the recorded status and headers. It drops a recorded
  ``Content-Length``, ``Content-Encoding`` or ``Transfer-Encoding`` and sets
  ``Content-Length`` to the served body. It records each request body, and
  credentials from the environment, such as ``.netrc``, never reach it.
- A malformed fixture, or one with an unknown status, fails validation when
  it is loaded.
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import pytest
from azure.core import PipelineClient
from azure.core.pipeline.policies import BearerTokenCredentialPolicy
from azure.core.rest import HttpRequest
from azure.identity import DefaultAzureCredential
from azure.identity.aio import DefaultAzureCredential as AsyncDefaultCredential
from pydantic import ValidationError

from pharma_infra.core.context import Context
from pharma_load.azure_auth import AzureAuth, azure_auth

from ..azure_replay import (
    Fixture,
    ReplayTransport,
    StaticCredential,
    UnrecordedRequestError,
    load_fixture,
    unrecorded_graph_transport,
)

BASE = "https://api.fabric.microsoft.com/v1"
WORKSPACES = f"{BASE}/workspaces"


def fixture(
    method: str,
    url: str,
    status: int = 200,
    body: object = None,
    headers: Mapping[str, str] | None = None,
) -> Fixture:
    return Fixture.model_validate(
        {
            "source": "docs",
            "doc": "https://learn.microsoft.com/en-us/rest/api/fabric/",
            "request": {"method": method, "url": url},
            "response": {
                "status": status,
                "headers": {"Content-Type": "application/json", **(headers or {})},
                "body": body,
            },
        }
    )


def client(
    transport: ReplayTransport, *, auth: bool = True
) -> PipelineClient[HttpRequest, Any]:
    scope = "https://api.fabric.microsoft.com/.default"
    policies = [BearerTokenCredentialPolicy(StaticCredential(), scope)] if auth else []
    return PipelineClient(BASE, policies=policies, transport=transport)


def get(transport: ReplayTransport, url: str) -> Any:  # noqa: ANN401
    response = client(transport).send_request(HttpRequest("GET", url))
    return response.status_code, response.json()


def test_azure_auth_builds_default_credential_and_keeps_transport() -> None:
    transport, graph_transport = ReplayTransport([]), unrecorded_graph_transport()
    auth = azure_auth({}, transport=transport, graph_transport=graph_transport)
    assert isinstance(auth.credential, DefaultAzureCredential)
    assert not isinstance(auth.credential, AsyncDefaultCredential)
    assert auth.transport is transport
    assert auth.graph_transport is graph_transport
    assert auth.graph_credential is None
    default = azure_auth({})
    assert (default.transport, default.graph_transport) == (None, None)


def test_context_azure_is_lazy_cached_and_gets_env() -> None:
    calls: list[Mapping[str, str]] = []
    made = AzureAuth(credential=StaticCredential())

    def make_azure(env: Mapping[str, str]) -> AzureAuth:
        calls.append(env)
        return made

    ctx = Context(env={"AZURE_TENANT_ID": "t"}, make_azure=make_azure)
    assert calls == []
    assert ctx.azure() is made
    assert ctx.azure() is made
    assert calls == [{"AZURE_TENANT_ID": "t"}]


def test_replay_serves_a_response_through_the_pipeline() -> None:
    transport = ReplayTransport([fixture("GET", WORKSPACES, body={"value": []})])
    assert get(transport, WORKSPACES) == (200, {"value": []})
    [received] = transport.received
    assert (received.method, received.url) == ("GET", WORKSPACES)
    assert received.headers["Authorization"] == "Bearer fake-token"
    transport.assert_all_used()


def test_same_url_responses_are_served_in_order() -> None:
    url = f"{BASE}/operations/op-1"
    transport = ReplayTransport(
        [
            fixture("GET", url, body={"status": "Running"}),
            fixture("GET", url, body={"status": "Succeeded"}),
        ]
    )
    assert get(transport, url)[1] == {"status": "Running"}
    assert get(transport, url)[1] == {"status": "Succeeded"}
    with pytest.raises(UnrecordedRequestError, match=re.escape(f"GET {url}")):
        get(transport, url)


def test_unrecorded_request_fails_and_names_method_and_url() -> None:
    transport = ReplayTransport([fixture("GET", WORKSPACES, body={})])
    with pytest.raises(
        UnrecordedRequestError, match=re.escape(f"DELETE {WORKSPACES}/w1")
    ):
        client(transport).send_request(HttpRequest("DELETE", f"{WORKSPACES}/w1"))


def test_empty_transport_fails_on_the_first_request() -> None:
    transport = ReplayTransport([])
    with pytest.raises(UnrecordedRequestError, match=re.escape(f"GET {WORKSPACES}")):
        get(transport, WORKSPACES)
    transport.assert_all_used()


def test_assert_all_used_names_the_unused_response() -> None:
    transport = ReplayTransport([fixture("POST", f"{WORKSPACES}/w1/lakehouses")])
    with pytest.raises(AssertionError, match=r"POST .*/w1/lakehouses"):
        transport.assert_all_used()


def test_query_is_unordered_and_api_version_only_when_recorded() -> None:
    listed = f"{WORKSPACES}?roles=Admin&type=Lakehouse"
    pinned = f"{BASE}/capacities?api-version=2023-11-01"
    transport = ReplayTransport(
        [fixture("GET", listed, body={}), fixture("GET", pinned, body={})]
    )
    reordered = f"{WORKSPACES}?type=Lakehouse&roles=Admin&api-version=1"
    assert get(transport, reordered) == (200, {})
    with pytest.raises(UnrecordedRequestError):
        get(transport, f"{BASE}/capacities?api-version=2024-01-01")
    assert get(transport, pinned) == (200, {})
    with pytest.raises(UnrecordedRequestError):
        get(transport, f"{WORKSPACES}?roles=Admin")


QUERY = "?filter=&api-version="


@pytest.mark.parametrize(
    "request_url",
    [
        pytest.param(
            f"https://api.fabric.microsoft.com:443/v1/workspaces{QUERY}", id="host"
        ),
        pytest.param(
            f"http://api.fabric.microsoft.com/v1/workspaces{QUERY}", id="scheme"
        ),
        pytest.param(f"{BASE}/workspace{QUERY}", id="path"),
        pytest.param(f"{WORKSPACES}?api-version=", id="blank-value"),
        pytest.param(f"{WORKSPACES}?filter=&api-version=1", id="blank-api-version"),
    ],
)
def test_request_differing_only_in_one_part_fails(request_url: str) -> None:
    recorded = f"{WORKSPACES}{QUERY}"
    transport = ReplayTransport([fixture("GET", recorded, body={})])
    replay = client(transport, auth=False)
    with pytest.raises(UnrecordedRequestError):
        replay.send_request(HttpRequest("GET", request_url))
    assert replay.send_request(HttpRequest("GET", recorded)).json() == {}


def test_request_differing_only_in_method_fails() -> None:
    transport = ReplayTransport([fixture("GET", WORKSPACES, body={})])
    with pytest.raises(UnrecordedRequestError):
        client(transport).send_request(HttpRequest("POST", WORKSPACES))
    assert get(transport, WORKSPACES) == (200, {})


def test_http_urls_are_replayed_too() -> None:
    url = "http://localhost/v1/items"
    transport = ReplayTransport([fixture("GET", url, body={"value": []})])
    response = client(transport, auth=False).send_request(HttpRequest("GET", url))
    assert response.json() == {"value": []}


def test_replay_serves_recorded_status_and_headers() -> None:
    operation = f"{BASE}/operations/op-1"
    transport = ReplayTransport(
        [
            fixture("GET", f"{WORKSPACES}/missing", status=404, body={"code": "x"}),
            fixture("POST", WORKSPACES, status=202, headers={"Location": operation}),
        ]
    )
    assert get(transport, f"{WORKSPACES}/missing") == (404, {"code": "x"})
    accepted = client(transport).send_request(HttpRequest("POST", WORKSPACES))
    assert accepted.status_code == 202
    assert accepted.headers["Location"] == operation


def test_replay_records_the_request_body() -> None:
    transport = ReplayTransport([fixture("POST", WORKSPACES, status=201, body={})])
    payload = {"displayName": "pharma"}
    client(transport).send_request(HttpRequest("POST", WORKSPACES, json=payload))
    [received] = transport.received
    assert received.body is not None
    assert json.loads(received.body) == payload


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("Content-Length", "999"),
        ("Content-Encoding", "gzip"),
        ("Transfer-Encoding", "chunked"),
    ],
)
def test_recorded_wire_headers_are_replaced(name: str, value: str) -> None:
    body = {"value": [{"id": "w1"}]}
    transport = ReplayTransport(
        [fixture("GET", WORKSPACES, body=body, headers={name: value})]
    )
    response = client(transport).send_request(HttpRequest("GET", WORKSPACES))
    assert response.json() == body
    assert response.headers["Content-Length"] == str(len(json.dumps(body)))
    assert "Content-Encoding" not in response.headers
    assert "Transfer-Encoding" not in response.headers


def test_netrc_credentials_never_reach_replay(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    netrc = tmp_path / "netrc"
    netrc.write_text("machine api.fabric.microsoft.com login user password secret\n")
    netrc.chmod(0o600)
    monkeypatch.setenv("NETRC", str(netrc))
    transport = ReplayTransport([fixture("GET", WORKSPACES, body={})])
    client(transport, auth=False).send_request(HttpRequest("GET", WORKSPACES))
    [received] = transport.received
    assert "Authorization" not in received.headers


def test_unknown_status_fails_validation() -> None:
    with pytest.raises(ValidationError):
        fixture("GET", WORKSPACES, status=299)


def test_load_fixture_reads_area_and_name(tmp_path: Path) -> None:
    path = tmp_path / "fabric" / "list_workspaces.json"
    path.parent.mkdir()
    path.write_text(fixture("GET", WORKSPACES, body={"value": []}).model_dump_json())
    loaded = load_fixture("fabric", "list_workspaces", root=tmp_path)
    assert get(ReplayTransport([loaded]), WORKSPACES) == (200, {"value": []})


def test_malformed_fixture_fails_validation(tmp_path: Path) -> None:
    path = tmp_path / "fabric" / "bad.json"
    path.parent.mkdir()
    path.write_text(json.dumps({"source": "docs", "request": {"method": "GET"}}))
    with pytest.raises(ValidationError):
        load_fixture("fabric", "bad", root=tmp_path)


def _write_with_source(root: Path, source: str) -> None:
    data = fixture("GET", WORKSPACES, body={"value": []}).model_dump(mode="json")
    path = root / "fabric" / "hand_built.json"
    path.parent.mkdir()
    path.write_text(json.dumps({**data, "source": source}))


def test_a_synthesized_fixture_loads_and_replays(tmp_path: Path) -> None:
    _write_with_source(tmp_path, "synthesized")
    loaded = load_fixture("fabric", "hand_built", root=tmp_path)
    assert loaded.source == "synthesized"
    assert get(ReplayTransport([loaded]), WORKSPACES) == (200, {"value": []})


def test_an_unknown_fixture_source_fails_validation(tmp_path: Path) -> None:
    _write_with_source(tmp_path, "made-up")
    with pytest.raises(ValidationError):
        load_fixture("fabric", "hand_built", root=tmp_path)
