"""The anthropic route: the route setting, the direct client and the offline fence."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx2
import pytest

from pharma_eval.agent.cli_check import model_client
from pharma_eval.agent.config import (
    ConfigError,
    HarnessConfig,
    LLMRoute,
    LLMSettings,
    load_harness_config,
)
from pharma_eval.agent.llm import REQUEST_TAGS_HEADER, AnthropicMessagesClient, Gateway

from ._gateway_fakes import ENDPOINT, HOST, PROFILE, _ask

STREAM = Path(__file__).parents[1] / "fixtures/agent/direct_api/messages_stream.sse"
SONNET = "claude-sonnet-5-5"
PLACEHOLDER_KEY = "sk-ant-test-placeholder"
SHELL_HEADERS = "x-coding-agent-mode: true"


def _offline_key(monkeypatch: pytest.MonkeyPatch) -> None:
    """A fixed placeholder key, and no shell setting that moves the SDK's host."""
    monkeypatch.setenv("ANTHROPIC_API_KEY", PLACEHOLDER_KEY)
    monkeypatch.delenv("ANTHROPIC_BASE_URL", raising=False)


def _replay(sent: list[httpx2.Request]) -> httpx2.MockTransport:
    def handler(request: httpx2.Request) -> httpx2.Response:
        sent.append(request)
        return httpx2.Response(
            200,
            headers={"content-type": "text/event-stream"},
            content=STREAM.read_bytes(),
        )

    return httpx2.MockTransport(handler)


@pytest.mark.parametrize(
    ("llm_block", "expected"),
    [
        ("llm: {endpoint: e}", LLMRoute.GATEWAY),
        ("llm: {route: gateway}", LLMRoute.GATEWAY),
        ("llm: {route: anthropic}", LLMRoute.ANTHROPIC),
        ("llm: {route: direct}", ConfigError),
    ],
)
def test_the_route_setting_loads_or_refuses(
    tmp_path: Path, llm_block: str, expected: object
) -> None:
    path = tmp_path / "harness.yaml"
    path.write_text(f"model: {SONNET}\n{llm_block}\n")
    if expected is ConfigError:
        with pytest.raises(ConfigError, match="direct"):
            load_harness_config(path)
        return
    assert load_harness_config(path).llm.route is expected


def test_the_direct_client_sends_to_anthropic_without_shell_headers_or_tags(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _offline_key(monkeypatch)
    monkeypatch.setenv("ANTHROPIC_CUSTOM_HEADERS", SHELL_HEADERS)
    sent: list[httpx2.Request] = []
    llm = AnthropicMessagesClient.for_anthropic(
        model=SONNET, max_tokens=1024, effort="high", transport=_replay(sent)
    )
    response = _ask(llm, tags={"run_id": "B1_W_Q1_r1"})
    [request] = sent
    assert request.url.host == "api.anthropic.com"
    assert request.url.path == "/v1/messages"
    assert "x-coding-agent-mode" not in request.headers
    assert REQUEST_TAGS_HEADER not in request.headers
    assert not [name for name in request.headers if "databricks" in name.lower()]
    assert (response.model, response.stop_reason) == (SONNET, "end_turn")
    assert response.content == [{"type": "text", "text": "OK"}]
    assert response.usage.as_dict() == {
        "input": 21,
        "output": 4,
        "cache_read": 0,
        "cache_write": 18,
    }


@pytest.mark.parametrize(
    ("route", "factory", "gateway_args", "model"),
    [
        (LLMRoute.GATEWAY, "for_gateway", (Gateway(host=HOST, profile=PROFILE),), ENDPOINT),
        (LLMRoute.ANTHROPIC, "for_anthropic", (), SONNET),
    ],
)
def test_the_runner_and_preflight_build_the_client_the_route_names(
    monkeypatch: pytest.MonkeyPatch,
    route: LLMRoute,
    factory: str,
    gateway_args: tuple[Gateway, ...],
    model: str,
) -> None:
    monkeypatch.setenv("DATABRICKS_HOST", HOST)
    monkeypatch.setenv("DATABRICKS_CONFIG_PROFILE", PROFILE)
    _offline_key(monkeypatch)
    calls: list[tuple[str, tuple[Any, ...], dict[str, Any]]] = []
    sent: list[httpx2.Request] = []
    direct = AnthropicMessagesClient.for_anthropic

    def recorder(name: str) -> Any:
        def build(*args: Any, **kwargs: Any) -> AnthropicMessagesClient:
            calls.append((name, args, kwargs))
            return direct(**kwargs, transport=_replay(sent))

        return build

    for name in ("for_gateway", "for_anthropic"):
        monkeypatch.setattr(AnthropicMessagesClient, name, recorder(name))
    harness = HarnessConfig(model=SONNET, llm=LLMSettings(endpoint=ENDPOINT, route=route))
    _ask(model_client(harness, max_tokens=2048))
    settings = {"max_tokens": 2048, "effort": "high", "thinking_display": "summarized"}
    assert calls == [(factory, gateway_args, {"model": model, **settings})]
    assert json.loads(sent[0].content)["model"] == model


def test_the_offline_fence_stops_the_direct_client(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _offline_key(monkeypatch)
    llm = AnthropicMessagesClient.for_anthropic(
        model=SONNET, max_tokens=1024, effort="high"
    )
    with pytest.raises(BaseException) as caught:
        _ask(llm)
    assert (type(caught.value).__name__, str(caught.value)) == (
        "LiveClientInTests",
        "live HTTP in tests",
    )
