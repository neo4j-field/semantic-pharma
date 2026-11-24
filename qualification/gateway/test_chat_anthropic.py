"""Offline wire qualification for the exact Phase 1 SDK pair."""

import json
import os
import shlex
import socket
from collections.abc import Callable, Iterator
from datetime import datetime, timedelta, tzinfo
from importlib.metadata import version
from pathlib import Path
from typing import Any

import anthropic
import httpx2
import pytest
from databricks.sdk import oauth
from databricks.sdk.core import Config
from jsonschema import Draft202012Validator
from langchain_anthropic import ChatAnthropic
from langchain_anthropic.chat_models import (
    AnthropicConnectionError,
    AnthropicTimeoutError,
)
from langchain_core.messages import (
    BaseMessage,
    HumanMessage,
    SystemMessage,
    ToolMessage,
)
from langchain_core.runnables import RunnableLambda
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


def test_exact_sdk_pair() -> None:
    assert version("langchain-anthropic") == "1.7.12"
    assert version("anthropic") == "2.13.0"
    assert version("langchain-core") == "1.8.4"
    assert version("databricks-sdk") == "0.170.0"
    assert version("httpx2") == "2.16.2"


def test_per_call_oauth_header_stays_stale_on_sdk_retry(
    gateway: Callable[[Handler], list[httpx2.Request]],
    oauth_profile: tuple[Config, Callable[[], None]],
) -> None:
    config, expire_token = oauth_profile
    assert config.authenticate() == {"Authorization": OLD_TOKEN}
    replies = iter([429, 401, 200])

    def handle(request: httpx2.Request) -> httpx2.Response:
        status = next(replies)
        if status == 429:
            expire_token()
            assert config.authenticate() == {"Authorization": NEW_TOKEN}
            return error_response(status, "rate_limit_error")
        if status == 401:
            return error_response(status, "authentication_error")
        return text_response(request)

    sent = gateway(handle)
    initial_headers = config.authenticate()
    chat = model(max_retries=3, default_headers=initial_headers)
    messages = [HumanMessage("Return the fixture answer.")]
    with pytest.raises(anthropic.AuthenticationError, match="fixture"):
        chat.invoke(messages, extra_headers=request_tags(AGENT_TAGS) | initial_headers)

    assert len(sent) == 2
    assert [request.headers["Authorization"] for request in sent] == [
        OLD_TOKEN,
        OLD_TOKEN,
    ]
    assert sent[0].content == sent[1].content
    # The runnable must start a new invocation to use newly obtained headers.
    answer = chat.invoke(
        messages,
        extra_headers=request_tags(AGENT_TAGS) | config.authenticate(),
    )
    assert answer.content == "Done"
    assert sent[2].headers["Authorization"] == NEW_TOKEN
    assert all("x-api-key" not in request.headers for request in sent)
    assert [json.loads(request.headers[TAG_HEADER]) for request in sent] == [
        AGENT_TAGS,
        AGENT_TAGS,
        AGENT_TAGS,
    ]


@pytest.mark.parametrize(
    "option",
    [
        "http_client",
        "http_async_client",
        "client",
        "auth_token",
        "credentials",
        "middleware",
    ],
)
def test_sdk_constructor_options_cannot_configure_chat_anthropic(
    option: str, gateway: Callable[[Handler], list[httpx2.Request]]
) -> None:
    sent = gateway(text_response)
    with pytest.warns(UserWarning, match="model_kwargs"):
        chat = model(**{option: "fixture"})
    with pytest.raises(TypeError, match=rf"unexpected keyword argument '{option}'"):
        chat.invoke([HumanMessage("Hello")])
    assert sent == []


@pytest.mark.parametrize("status", [400, 401, 403, 404, 413])
def test_permanent_http_errors_are_not_retried(
    status: int, gateway: Callable[[Handler], list[httpx2.Request]]
) -> None:
    sent = gateway(lambda _: error_response(status, "fixture_error"))

    with pytest.raises(anthropic.APIStatusError, match="fixture") as failure:
        model(max_retries=2).invoke([HumanMessage("Hello")])

    assert failure.value.status_code == status
    assert len(sent) == 1


@pytest.mark.parametrize("status", [408, 409, 429, 503])
def test_transient_http_errors_respect_retry_budget(
    status: int, gateway: Callable[[Handler], list[httpx2.Request]]
) -> None:
    sent = gateway(lambda _: error_response(status, "fixture_error"))

    with pytest.raises(anthropic.APIStatusError, match="fixture") as failure:
        model(max_retries=2).invoke(
            [HumanMessage("Hello")], extra_headers=request_tags(AGENT_TAGS)
        )

    assert failure.value.status_code == status
    assert [request.headers["x-stainless-retry-count"] for request in sent] == [
        "0",
        "1",
        "2",
    ]
    assert all(
        json.loads(request.headers[TAG_HEADER]) == AGENT_TAGS for request in sent
    )
    assert len({request.content for request in sent}) == 1


@pytest.mark.parametrize(
    ("transport_error", "sdk_error"),
    [
        (httpx2.ConnectError, AnthropicConnectionError),
        (httpx2.ReadTimeout, AnthropicTimeoutError),
    ],
)
def test_transport_errors_respect_retry_budget(
    transport_error: type[httpx2.RequestError],
    sdk_error: type[anthropic.APIConnectionError],
    gateway: Callable[[Handler], list[httpx2.Request]],
) -> None:
    def handle(request: httpx2.Request) -> httpx2.Response:
        raise transport_error("fixture", request=request)

    sent = gateway(handle)
    with pytest.raises(sdk_error) as failure:
        model(max_retries=1).invoke([HumanMessage("Hello")])

    assert isinstance(failure.value.__cause__, anthropic.APIConnectionError)
    assert len(sent) == 2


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


@pytest.mark.parametrize("streaming", [False, True], ids=["json", "sse"])
def test_two_tool_rounds_preserve_signed_history(
    streaming: bool, gateway: Callable[[Handler], list[httpx2.Request]]
) -> None:
    first = [
        {"type": "thinking", "thinking": "Fixture summary", "signature": "sig-summary"},
        {"type": "text", "text": "Checking two sources."},
        {"type": "thinking", "thinking": "", "signature": "sig-empty"},
        {"type": "redacted_thinking", "data": "opaque-fixture-data"},
        tool_use("first_source", "toolu_first"),
        tool_use("second_source", "toolu_second"),
    ]
    second = [
        {"type": "thinking", "thinking": "", "signature": "sig-next"},
        tool_use("first_source", "toolu_third"),
    ]
    final = [{"type": "text", "text": "Checked."}]
    replies = iter([(first, "tool_use"), (second, "tool_use"), (final, "end_turn")])

    def handle(_request: httpx2.Request) -> httpx2.Response:
        blocks, stop = next(replies)
        if streaming:
            return streaming_response(blocks, stop)
        return httpx2.Response(200, json=message(blocks, stop))

    sent = gateway(handle)
    tools = [tool("first_source"), tool("second_source")]
    chat = model(streaming=streaming).bind_tools(
        tools,
        extra_headers=request_tags(AGENT_TAGS),
        cache_control={"type": "ephemeral"},
    )
    history = [SystemMessage(SYSTEM), HumanMessage("Check both fixture sources.")]
    for expected_ids in (["toolu_first", "toolu_second"], ["toolu_third"]):
        assistant = chat.invoke(history)
        assert assistant.response_metadata["stop_reason"] == "tool_use"
        assert [call["id"] for call in assistant.tool_calls] == expected_ids
        history.append(assistant)
        history.extend(
            ToolMessage(f"Result for {call_id}", tool_call_id=call_id)
            for call_id in expected_ids
        )
    answer = chat.invoke(history)
    assert answer.text == "Checked."
    assert answer.response_metadata["stop_reason"] == "end_turn"
    usage = answer.usage_metadata
    assert usage is not None
    assert usage["input_tokens"] == 16
    assert usage["output_tokens"] == 3
    assert usage["input_token_details"] == {"cache_read": 4, "cache_creation": 2}

    initial, replay_one, replay_two = [json.loads(request.content) for request in sent]
    for request, body in zip(sent, (initial, replay_one, replay_two), strict=True):
        assert request.headers["Authorization"] == OLD_TOKEN
        assert json.loads(request.headers[TAG_HEADER]) == AGENT_TAGS
        assert body["system"] == SYSTEM
        assert body["tools"] == tools
        assert body["model"] == ENDPOINT
        assert body["max_tokens"] == 1024
        assert body["thinking"] == {"type": "adaptive", "display": "summarized"}
        assert body["output_config"] == {"effort": "high"}
        assert body["cache_control"] == {"type": "ephemeral"}
        assert body.get("stream", False) is streaming
    assert replay_one["messages"][:-2] == initial["messages"]
    assert replay_two["messages"][:-2] == replay_one["messages"]

    for body, blocks, call_ids in (
        (replay_one, first, ["toolu_first", "toolu_second"]),
        (replay_two, second, ["toolu_third"]),
    ):
        assistant, user = body["messages"][-2:]
        assert assistant == {"role": "assistant", "content": blocks}
        assert user["role"] == "user"
        assert [
            (result["type"], result["tool_use_id"], result["content"])
            for result in user["content"]
        ] == [("tool_result", call_id, f"Result for {call_id}") for call_id in call_ids]


def test_sse_output_only_delta_drops_input_and_cache_usage_in_chat_anthropic(
    gateway: Callable[[Handler], list[httpx2.Request]],
) -> None:
    blocks = [{"type": "text", "text": "Done"}]
    sent = gateway(
        lambda _: streaming_response(blocks, "end_turn", complete_delta_usage=False)
    )
    answer = model(streaming=True).invoke([HumanMessage("Hello")])
    assert answer.text == "Done"
    assert answer.usage_metadata == {
        "input_tokens": 0,
        "output_tokens": 3,
        "total_tokens": 3,
        "input_token_details": {},
    }

    # The maintained SDK aggregates both events from the same SSE fixture.
    with (
        anthropic.Anthropic(
            base_url=BASE_URL,
            auth_token=OLD_TOKEN.removeprefix("Bearer "),
            max_retries=0,
        ) as sdk,
        sdk.messages.stream(
            model=ENDPOINT,
            max_tokens=1024,
            messages=[{"role": "user", "content": "Hello"}],
        ) as stream,
    ):
        usage = stream.get_final_message().usage
    assert usage.model_dump(include=set(USAGE)) == USAGE
    assert len(sent) == 2


@pytest.mark.parametrize("stop", ["max_tokens", "refusal"])
@pytest.mark.parametrize("streaming", [False, True], ids=["json", "sse"])
def test_terminal_stop_is_exposed_as_response_metadata(
    stop: str,
    streaming: bool,
    gateway: Callable[[Handler], list[httpx2.Request]],
) -> None:
    blocks = [{"type": "text", "text": "Partial answer"}]

    def handle(_request: httpx2.Request) -> httpx2.Response:
        if streaming:
            return streaming_response(blocks, stop)
        return httpx2.Response(200, json=message(blocks, stop))

    sent = gateway(handle)
    answer = model(streaming=streaming).invoke([HumanMessage("Hello")])
    assert answer.response_metadata["stop_reason"] == stop
    assert len(sent) == 1


@pytest.mark.parametrize("streaming", [False, True], ids=["json", "sse"])
def test_framework_invocation_retry_can_refresh_bearer(
    streaming: bool,
    gateway: Callable[[Handler], list[httpx2.Request]],
    oauth_profile: tuple[Config, Callable[[], None]],
) -> None:
    config, expire_token = oauth_profile

    def handle(request: httpx2.Request) -> httpx2.Response:
        bearer = request.headers["Authorization"]
        if bearer == OLD_TOKEN:
            expire_token()
            return error_response(429, "rate_limit_error")
        assert bearer == NEW_TOKEN
        if streaming:
            return streaming_response([{"type": "text", "text": "Done"}], "end_turn")
        return text_response(request)

    sent = gateway(handle)
    chat = model(streaming=streaming, default_headers=None)

    def invoke(messages: list[HumanMessage]) -> BaseMessage:
        headers = request_tags(AGENT_TAGS) | config.authenticate()
        return chat.invoke(messages, extra_headers=headers)

    retry = RunnableLambda(invoke).with_retry(
        retry_if_exception_type=(anthropic.RateLimitError,),
        wait_exponential_jitter=False,
        stop_after_attempt=2,
    )
    assert retry.invoke([HumanMessage("Hello")]).text == "Done"
    assert [request.headers["Authorization"] for request in sent] == [
        OLD_TOKEN,
        NEW_TOKEN,
    ]
    assert all(request.headers["x-stainless-retry-count"] == "0" for request in sent)
    assert all(
        json.loads(request.headers[TAG_HEADER]) == AGENT_TAGS for request in sent
    )
    assert all("x-api-key" not in request.headers for request in sent)
    first, second = sent
    assert first.content == second.content
    assert json.loads(first.content).get("stream", False) is streaming


def grader_schema() -> dict[str, Any]:
    return json.loads((ROOT / "eval/grader/grader_schema.json").read_text("utf-8"))


def test_native_grader_rejects_untitled_benchmark_schema(
    gateway: Callable[[Handler], list[httpx2.Request]],
) -> None:
    sent = gateway(text_response)
    with pytest.raises(ValueError, match="top-level 'title' key"):
        model().with_structured_output(grader_schema(), method="json_schema")
    assert sent == []


@pytest.mark.parametrize("streaming", [False, True], ids=["json", "sse"])
def test_native_structured_grading_with_schema_title(
    streaming: bool, gateway: Callable[[Handler], list[httpx2.Request]]
) -> None:
    schema = grader_schema() | {"title": "BenchmarkGrade"}
    grade = {
        "verdict": "correct",
        "score": 1,
        "correct_facts": ["Matched fixture record."],
        "missed_or_wrong": [],
        "rationale": "The answer matched the fixture key.",
    }
    Draft202012Validator.check_schema(schema)
    Draft202012Validator(schema).validate(grade)
    tags = {"role": "grader"}

    def handle(_request: httpx2.Request) -> httpx2.Response:
        blocks = [{"type": "text", "text": json.dumps(grade)}]
        if streaming:
            return streaming_response(blocks, "end_turn")
        return httpx2.Response(200, json=message(blocks))

    sent = gateway(handle)
    grader = model(streaming=streaming).with_structured_output(
        schema, method="json_schema"
    )
    parsed = grader.invoke(
        [HumanMessage("Grade the fixture.")], extra_headers=request_tags(tags)
    )
    assert parsed == grade
    [request] = sent
    body = json.loads(request.content)
    # The SDK normalizes the enum schema. Its string values imply the string type.
    properties = schema["properties"]
    wire_schema = schema | {
        "properties": properties | {"verdict": {"enum": properties["verdict"]["enum"]}}
    }
    Draft202012Validator.check_schema(wire_schema)
    Draft202012Validator(wire_schema).validate(grade)
    assert body["output_config"] == {
        "effort": "high",
        "format": {"type": "json_schema", "schema": wire_schema},
    }
    assert "tool_choice" not in body
    assert "tools" not in body
    assert request.headers["Authorization"] == OLD_TOKEN
    assert json.loads(request.headers[TAG_HEADER]) == tags


def test_native_grading_parses_but_does_not_validate_dict_schema(
    gateway: Callable[[Handler], list[httpx2.Request]],
) -> None:
    schema = grader_schema() | {"title": "BenchmarkGrade"}
    invalid_grade = {"score": "not a number"}

    def handle(_request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(
            200, json=message([{"type": "text", "text": json.dumps(invalid_grade)}])
        )

    gateway(handle)
    parsed = (
        model()
        .with_structured_output(schema, method="json_schema")
        .invoke([HumanMessage("Grade the fixture.")])
    )
    assert parsed == invalid_grade
    assert not Draft202012Validator(schema).is_valid(parsed)


def test_strict_thinking_prefix_control_serializes_to_gateway(
    gateway: Callable[[Handler], list[httpx2.Request]],
) -> None:
    sent = gateway(text_response)
    model(betas=[PREFIX_BETA], thinking=STRICT_THINKING).invoke(
        [SystemMessage(SYSTEM), HumanMessage("Hello")]
    )
    [request] = sent
    assert PREFIX_BETA in request.headers["anthropic-beta"].split(",")
    assert json.loads(request.content)["thinking"] == STRICT_THINKING
