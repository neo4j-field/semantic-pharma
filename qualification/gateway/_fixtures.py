"""Synthetic OAuth, Messages transport, and SSE fixtures."""

import json
import os
import shlex
import socket
from collections.abc import Callable, Iterator
from datetime import datetime, timedelta, tzinfo
from pathlib import Path
from typing import Any

import httpx2
import pytest
from databricks.sdk import oauth
from databricks.sdk.core import Config
from langchain_anthropic import ChatAnthropic
from requests import HTTPError
from requests.adapters import BaseAdapter

ROOT = Path(__file__).resolve().parents[2]
HOST = "https://adb-gateway-fixture.azuredatabricks.net"
BASE_URL = f"{HOST}/ai-gateway/anthropic"
ENDPOINT = "system.ai.claude-opus-5-5"
TAG_HEADER = "Databricks-Ai-Gateway-Request-Tags"
AGENT_TAGS = {"run_id": "B1_W_Q1_r1"}
PROFILE = "fixture-operator"
OLD_TOKEN = "Bearer synthetic-before-refresh"
NEW_TOKEN = "Bearer synthetic-after-refresh"
SYSTEM = "Use tools to check the fixture records."
PREFIX_BETA = "thinking-binding-controls-2026-08-01"
STRICT_THINKING = {
    "type": "adaptive",
    "display": "summarized",
    "block_binding": {"prefix_mismatch_behavior": "error"},
}
USAGE = {
    "input_tokens": 10,
    "output_tokens": 3,
    "cache_read_input_tokens": 4,
    "cache_creation_input_tokens": 2,
}

Handler = Callable[[httpx2.Request], httpx2.Response]


@pytest.fixture(autouse=True)
def isolated_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in os.environ:
        if name.startswith(("ANTHROPIC_", "DATABRICKS_", "LANGCHAIN_", "LANGSMITH_")):
            monkeypatch.delenv(name)
    for name in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY"):
        monkeypatch.delenv(name, raising=False)
        monkeypatch.delenv(name.lower(), raising=False)
    monkeypatch.setenv("OTEL_SDK_DISABLED", "true")

    def deny_network(*_args: object, **_kwargs: object) -> None:
        pytest.fail("a qualification probe attempted to open a network connection")

    monkeypatch.setattr(socket, "getaddrinfo", deny_network)
    monkeypatch.setattr(socket.socket, "connect", deny_network)
    monkeypatch.setattr(socket.socket, "connect_ex", deny_network)


@pytest.fixture
def gateway(
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[Callable[[Handler], list[httpx2.Request]]]:
    """Intercept only at the public HTTP transport boundary, after SDK auth."""
    transports: list[httpx2.MockTransport] = []

    def install(handler: Handler) -> list[httpx2.Request]:
        requests: list[httpx2.Request] = []

        def receive(request: httpx2.Request) -> httpx2.Response:
            assert str(request.url) == f"{BASE_URL}/v1/messages"
            assert request.method == "POST"
            requests.append(request)
            return handler(request)

        transport = httpx2.MockTransport(receive)
        transports.append(transport)

        def handle(
            _transport: httpx2.HTTPTransport, request: httpx2.Request
        ) -> httpx2.Response:
            return transport.handle_request(request)

        monkeypatch.setattr(httpx2.HTTPTransport, "handle_request", handle)
        return requests

    yield install
    for transport in transports:
        transport.close()


def model(**options: Any) -> ChatAnthropic:
    settings = {
        "model": ENDPOINT,
        "base_url": BASE_URL,
        "api_key": "",
        "default_headers": {"Authorization": OLD_TOKEN},
        "max_tokens": 1024,
        "max_retries": 0,
        "thinking": {"type": "adaptive", "display": "summarized"},
        "effort": "high",
        "output_version": "v0",
        "cache": False,
    }
    return ChatAnthropic(**(settings | options))


def request_tags(tags: dict[str, str]) -> dict[str, str]:
    return {TAG_HEADER: json.dumps(tags)}


def message(
    content: list[dict[str, Any]], stop: str | None = "end_turn"
) -> dict[str, Any]:
    return {
        "id": "msg_fixture",
        "type": "message",
        "role": "assistant",
        "model": ENDPOINT,
        "content": content,
        "stop_reason": stop,
        "stop_sequence": None,
        "usage": USAGE,
    }


def error_response(status: int, error_type: str) -> httpx2.Response:
    return httpx2.Response(
        status,
        headers={"retry-after-ms": "1"},
        json={"type": "error", "error": {"type": error_type, "message": "fixture"}},
    )


def text_response(_request: httpx2.Request) -> httpx2.Response:
    return httpx2.Response(200, json=message([{"type": "text", "text": "Done"}]))


class NoWorkspaceMetadata(BaseAdapter):
    """The SDK's optional metadata lookup has no fixture resource."""

    def send(self, request: Any, **_options: Any) -> Any:
        assert request.url == f"{HOST}/.well-known/databricks-config"
        raise HTTPError("fixture has no workspace metadata")

    def close(self) -> None:
        pass


@pytest.fixture
def oauth_profile(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> tuple[Config, Callable[[], None]]:
    """Use the real Databricks SDK profile provider with a fake clock and CLI."""
    now = datetime(2026, 11, 24, 12)

    class FixtureDateTime(datetime):
        @classmethod
        def now(cls, tz: tzinfo | None = None) -> datetime:
            return now if tz is None else now.astimezone(tz)

    def expire_token() -> None:
        nonlocal now
        now += timedelta(minutes=2)

    monkeypatch.setattr(oauth, "datetime", FixtureDateTime)
    cli = tmp_path / "databricks"
    calls = tmp_path / "token-calls"
    expiry = now + timedelta(minutes=1)
    first = {
        "access_token": OLD_TOKEN.removeprefix("Bearer "),
        "token_type": "Bearer",
        "expiry": expiry.isoformat(),
    }
    second = first | {
        "access_token": NEW_TOKEN.removeprefix("Bearer "),
        "expiry": (expiry + timedelta(hours=1)).isoformat(),
    }
    cli.write_text(
        "#!/bin/sh\n"
        'case "$*" in\n'
        "  'version --output json')\n"
        """    echo '{"Major":0,"Minor":296,"Patch":0}' ;;\n"""
        f"  'auth token --profile {PROFILE} --force-refresh')\n"
        f"    if [ -e {shlex.quote(str(calls))} ]; then\n"
        f"      echo {shlex.quote(json.dumps(second))}\n"
        "    else\n"
        f"      touch {shlex.quote(str(calls))}\n"
        f"      echo {shlex.quote(json.dumps(first))}\n"
        "    fi ;;\n"
        "  *) exit 2 ;;\n"
        "esac\n",
        encoding="utf-8",
    )
    cli.chmod(0o755)
    config_file = tmp_path / "databrickscfg"
    config_file.write_text(
        f"[{PROFILE}]\nhost = {HOST}\nauth_type = databricks-cli\n"
        f"databricks_cli_path = {cli}\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("DATABRICKS_CONFIG_FILE", str(config_file))
    monkeypatch.setenv("DATABRICKS_CONFIG_PROFILE", PROFILE)
    config = Config(
        profile=os.environ["DATABRICKS_CONFIG_PROFILE"],
        auth_type="databricks-cli",
        disable_async_token_refresh=True,
        http_adapter=NoWorkspaceMetadata(),
    )
    return config, expire_token


def tool(name: str) -> dict[str, Any]:
    return {
        "name": name,
        "description": f"Read from {name}",
        "input_schema": {
            "type": "object",
            "properties": {"record": {"type": "string"}},
            "required": ["record"],
        },
    }


def tool_use(name: str, call_id: str) -> dict[str, Any]:
    return {
        "type": "tool_use",
        "name": name,
        "id": call_id,
        "input": {"record": call_id},
    }


def streaming_response(
    blocks: list[dict[str, Any]], stop: str, *, complete_delta_usage: bool = True
) -> httpx2.Response:
    events: list[dict[str, Any]] = []

    def emit(event: str, **payload: Any) -> None:
        events.append({"type": event, **payload})

    initial = message([], None)
    initial["usage"] = USAGE | {"output_tokens": 0}
    emit("message_start", message=initial)
    for index, block in enumerate(blocks):
        start = dict(block)
        deltas = []
        match block["type"]:
            case "thinking":
                start.update(thinking="", signature="")
                if block["thinking"]:
                    deltas.append(
                        {"type": "thinking_delta", "thinking": block["thinking"]}
                    )
                deltas.append(
                    {"type": "signature_delta", "signature": block["signature"]}
                )
            case "text":
                start["text"] = ""
                deltas.append({"type": "text_delta", "text": block["text"]})
            case "tool_use":
                start["input"] = {}
                arguments = json.dumps(block["input"])
                deltas.extend(
                    {"type": "input_json_delta", "partial_json": part}
                    for part in (arguments[:5], arguments[5:])
                )
        emit("content_block_start", index=index, content_block=start)
        for delta in deltas:
            emit("content_block_delta", index=index, delta=delta)
        emit("content_block_stop", index=index)
    emit(
        "message_delta",
        delta={"stop_reason": stop, "stop_sequence": None},
        usage=USAGE
        if complete_delta_usage
        else {"output_tokens": USAGE["output_tokens"]},
    )
    emit("message_stop")
    return httpx2.Response(
        200,
        headers={"content-type": "text/event-stream"},
        content="".join(
            f"event: {event['type']}\ndata: {json.dumps(event)}\n\n" for event in events
        ),
    )
