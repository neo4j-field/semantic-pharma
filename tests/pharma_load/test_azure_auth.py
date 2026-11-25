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
  ``api-version`` is compared only when the fixture names it.
- A malformed fixture fails validation when it is loaded.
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
from pydantic import ValidationError

from pharma_infra.core.context import Context
from pharma_load.azure_auth import AzureAuth, azure_auth

from ..azure_replay import (
    Fixture,
    ReplayTransport,
    StaticCredential,
    UnrecordedRequestError,
    load_fixture,
)

BASE = "https://api.fabric.microsoft.com/v1"
WORKSPACES = f"{BASE}/workspaces"


def fixture(method: str, url: str, status: int = 200, body: object = None) -> Fixture:
    return Fixture.model_validate(
        {
            "source": "docs",
            "doc": "https://learn.microsoft.com/en-us/rest/api/fabric/",
            "request": {"method": method, "url": url},
            "response": {
                "status": status,
                "headers": {"Content-Type": "application/json"},
                "body": body,
            },
        }
    )


def client(transport: ReplayTransport) -> PipelineClient[HttpRequest, Any]:
    policy = BearerTokenCredentialPolicy(
        StaticCredential(), "https://api.fabric.microsoft.com/.default"
    )
    return PipelineClient(BASE, policies=[policy], transport=transport)


def get(transport: ReplayTransport, url: str) -> Any:  # noqa: ANN401
    response = client(transport).send_request(HttpRequest("GET", url))
    return response.status_code, response.json()


def test_azure_auth_builds_default_credential_and_keeps_transport() -> None:
    transport, graph_transport = ReplayTransport([]), object()
    auth = azure_auth({}, transport=transport, graph_transport=graph_transport)
    assert isinstance(auth.credential, DefaultAzureCredential)
    assert auth.transport is transport
    assert auth.graph_transport is graph_transport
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
