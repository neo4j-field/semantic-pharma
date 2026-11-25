"""The model client against the Databricks AI Gateway, with a mock transport.

No test here signs in or reaches the network. The Databricks SDK config is a fake,
and the HTTP layer is an httpx2 MockTransport that answers like the Messages API.
"""

from __future__ import annotations

import json
import logging
import os
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx2
import pytest
import requests
from databricks.sdk import config as sdk_config

from pharma_eval.agent import cli
from pharma_eval.agent.config import (
    ConfigError,
    HarnessConfig,
    load_harness_config,
    load_principals,
)
from pharma_eval.agent.fakes import ScriptedLLM, text_response
from pharma_eval.agent.llm import (
    AI_GATEWAY_PATH,
    REQUEST_TAGS_HEADER,
    AnthropicMessagesClient,
    DatabricksTokenAuth,
    Gateway,
    LLMContextTooLongError,
    LLMError,
    LLMRequestError,
    _bare_host,
    _profile_settings,
)
from pharma_eval.agent.registry import ToolRegistry
from pharma_eval.agent.runner import Runner, RunSpec
from pharma_eval.questions import load_questions
from pharma_eval.records import Arm, RunRecord, read_runs
from pharma_eval.scoring import cli as score_cli
from pharma_eval.scoring.grader import GRADER_TAGS, Grader

HOST = "adb-1.azuredatabricks.net"
PROFILE = "operator"
TOKEN = "dapi-databricks-token"
ANTHROPIC_KEY = "sk-ant-must-never-be-sent"
ENDPOINT = "system.ai.claude-opus-5-5"
DONE = {"text": "OK"}

Handler = Callable[[httpx2.Request], httpx2.Response]

# What the Databricks SDK raises when `databricks auth token` fails. The CLI's own
# message follows the prefix.
CLI_OFFLINE = OSError(
    "cannot get access token: Error: Post "
    '"https://adb-1.azuredatabricks.net/oidc/v1/token": dial tcp: lookup '
    "adb-1.azuredatabricks.net: no such host"
)
CLI_LOGGED_OUT = OSError(
    "cannot get access token: Error: refresh token is invalid. Run `databricks "
    "auth login --profile operator` again"
)


class FakeConfig:
    """Stands in for databricks.sdk.core.Config. Counts each token it hands out."""

    def __init__(self, fail_with: Exception | None = None) -> None:
        self.fail_with = fail_with
        self.calls = 0

    def authenticate(self) -> dict[str, str]:
        self.calls += 1
        if self.fail_with is not None:
            raise self.fail_with
        return {"Authorization": f"Bearer {TOKEN}-{self.calls}"}


def _sse(usage: dict[str, Any] | None = None, text: str = "OK") -> bytes:
    """A streamed Messages API reply with one text block."""
    if usage is None:
        usage = {
            "input_tokens": 10,
            "output_tokens": 1,
            "cache_read_input_tokens": 4,
            "cache_creation_input_tokens": 2,
        }
    message = {
        "id": "msg_1",
        "type": "message",
        "role": "assistant",
        "model": ENDPOINT,
        "content": [],
        "stop_reason": None,
        "stop_sequence": None,
        "usage": usage,
    }
    events = [
        ("message_start", {"type": "message_start", "message": message}),
        (
            "content_block_start",
            {
                "type": "content_block_start",
                "index": 0,
                "content_block": {"type": "text", "text": ""},
            },
        ),
        (
            "content_block_delta",
            {
                "type": "content_block_delta",
                "index": 0,
                "delta": {"type": "text_delta", "text": text},
            },
        ),
        ("content_block_stop", {"type": "content_block_stop", "index": 0}),
        (
            "message_delta",
            {
                "type": "message_delta",
                "delta": {"stop_reason": "end_turn", "stop_sequence": None},
                "usage": {"output_tokens": 3},
            },
        ),
        ("message_stop", {"type": "message_stop"}),
    ]
    return "".join(
        f"event: {name}\ndata: {json.dumps(data)}\n\n" for name, data in events
    ).encode()


def _ok(request: httpx2.Request) -> httpx2.Response:
    return httpx2.Response(
        200, headers={"content-type": "text/event-stream"}, content=_sse()
    )


def _status(code: int, message: str = "no") -> Handler:
    def handler(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(
            code,
            # The SDK waits retry-after-ms before a retry.
            headers={"retry-after-ms": "1"},
            json={"type": "error", "error": {"type": "error", "message": message}},
        )

    return handler


def _client(
    handler: Handler,
    config: FakeConfig | None = None,
    *,
    max_retries: int = 0,
    sent: list[httpx2.Request] | None = None,
) -> AnthropicMessagesClient:
    def recording(request: httpx2.Request) -> httpx2.Response:
        if sent is not None:
            sent.append(request)
        return handler(request)

    gateway = Gateway(host=HOST, profile=PROFILE)
    auth = DatabricksTokenAuth(config or FakeConfig(), PROFILE)
    sdk = gateway.sdk_client(
        auth, max_retries=max_retries, transport=httpx2.MockTransport(recording)
    )
    return AnthropicMessagesClient(
        model=ENDPOINT, max_tokens=1024, effort="high", client=sdk
    )


def _ask(llm: AnthropicMessagesClient, **kwargs: Any) -> Any:
    return llm.create(
        system="sys", messages=[{"role": "user", "content": "hi"}], **kwargs
    )


# ------------------------------------------------------------ the request


def test_requests_go_to_the_gateway_with_a_databricks_token(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", ANTHROPIC_KEY)
    sent: list[httpx2.Request] = []
    response = _ask(_client(_ok, sent=sent), tags={"run_id": "B1_W_Q1_r1"})
    [request] = sent
    assert str(request.url) == f"https://{HOST}{AI_GATEWAY_PATH}/v1/messages"
    assert request.headers["authorization"] == f"Bearer {TOKEN}-1"
    assert ANTHROPIC_KEY not in str(request.headers)
    assert json.loads(request.headers[REQUEST_TAGS_HEADER]) == {"run_id": "B1_W_Q1_r1"}
    body = json.loads(request.content)
    assert body["model"] == ENDPOINT
    assert body["stream"] is True
    assert body["thinking"] == {"type": "adaptive", "display": "summarized"}
    assert body["output_config"] == {"effort": "high"}
    assert body["cache_control"] == {"type": "ephemeral"}
    assert response.content == [{"type": "text", "text": "OK"}]
    assert response.stop_reason == "end_turn"
    assert response.usage.as_dict() == {
        "input": 10,
        "output": 3,
        "cache_read": 4,
        "cache_write": 2,
    }


def test_shell_headers_never_reach_the_gateway(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """ANTHROPIC_CUSTOM_HEADERS stays set while the client is built and while the
    request goes out, and none of its headers are sent."""
    shell_headers = "User-Agent: shell-agent/1.0\nx-coding-agent-mode: true"
    monkeypatch.setenv("ANTHROPIC_CUSTOM_HEADERS", shell_headers)
    sent: list[httpx2.Request] = []
    _ask(_client(_ok, sent=sent))
    assert "x-coding-agent-mode" not in sent[0].headers
    assert sent[0].headers["user-agent"].startswith("Anthropic/Python")
    # The variable is restored for the rest of the process.
    assert os.environ["ANTHROPIC_CUSTOM_HEADERS"] == shell_headers


def test_untagged_requests_send_no_tags_header() -> None:
    sent: list[httpx2.Request] = []
    _ask(_client(_ok, sent=sent))
    assert REQUEST_TAGS_HEADER not in sent[0].headers


def test_every_attempt_gets_its_own_token() -> None:
    """A retry signs again, so a token that expires in a long batch is replaced."""
    replies = iter([_status(529), _ok])
    config = FakeConfig()
    sent: list[httpx2.Request] = []
    _ask(_client(lambda r: next(replies)(r), config, max_retries=1, sent=sent))
    assert config.calls == 2
    assert [r.headers["authorization"] for r in sent] == [
        f"Bearer {TOKEN}-1",
        f"Bearer {TOKEN}-2",
    ]


# ------------------------------------------------------------ errors


@pytest.mark.parametrize("code", [400, 401, 403, 404, 413, 422])
def test_a_refused_request_stops_the_batch(code: int) -> None:
    with pytest.raises(LLMRequestError) as exc:
        _ask(_client(_status(code)))
    assert str(code) in str(exc.value)
    assert not isinstance(exc.value, LLMContextTooLongError)


@pytest.mark.parametrize(
    ("code", "message"),
    [
        (400, "prompt is too long: 1000001 tokens > 1000000 maximum"),
        (400, "Prompt is too long"),
        (413, "prompt is too long: 1000001 tokens > 1000000 maximum"),
    ],
)
def test_a_conversation_over_the_context_window_is_its_own_error(
    code: int, message: str
) -> None:
    sent: list[httpx2.Request] = []
    with pytest.raises(LLMContextTooLongError) as exc:
        _ask(_client(_status(code, message), max_retries=2, sent=sent))
    assert str(code) in str(exc.value)
    # Sending the same conversation again cannot make it fit.
    assert len(sent) == 1


def test_the_gateway_wrapped_context_window_error_is_its_own_error() -> None:
    # The body the AI Gateway returned on 2026-11-24 for a 3M-token prompt to
    # system.ai.claude-opus-5-5: the Anthropic message inside a Databricks error.
    body = {
        "error_code": "BAD_REQUEST",
        "message": '{"message":"prompt is too long: 3000065 tokens > 1000000 maximum"}',
    }

    def handler(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(400, json=body)

    with pytest.raises(LLMContextTooLongError, match="prompt is too long"):
        _ask(_client(handler))


def test_a_413_without_the_prompt_text_names_a_size_limit() -> None:
    # A body-size limit in the gateway or a proxy would refuse every run alike.
    message = "Request exceeds the maximum allowed number of bytes."
    with pytest.raises(LLMRequestError, match="too large") as exc:
        _ask(_client(_status(413, message)))
    assert not isinstance(exc.value, LLMContextTooLongError)


def test_a_missing_endpoint_names_the_setting() -> None:
    with pytest.raises(LLMRequestError, match=r"llm\.endpoint"):
        _ask(_client(_status(404)))


@pytest.mark.parametrize("code", [408, 409, 429, 500, 503, 529])
def test_a_platform_failure_is_infra(code: int) -> None:
    with pytest.raises(LLMError):
        _ask(_client(_status(code)))


def test_a_profile_that_cannot_sign_in_stops_the_batch() -> None:
    config = FakeConfig(fail_with=ValueError("no profile named operator"))
    with pytest.raises(LLMRequestError, match=f"profile {PROFILE}"):
        _ask(_client(_ok, config))


def test_a_sign_in_that_loses_the_network_is_infra() -> None:
    config = FakeConfig(fail_with=requests.ConnectionError("reset by peer"))
    with pytest.raises(LLMError):
        _ask(_client(_ok, config))


def test_a_cli_token_refresh_without_network_is_infra() -> None:
    with pytest.raises(LLMError):
        _ask(_client(_ok, FakeConfig(fail_with=CLI_OFFLINE)))


def test_a_cli_login_that_expired_stops_the_batch() -> None:
    with pytest.raises(LLMRequestError, match="refresh token is invalid"):
        _ask(_client(_ok, FakeConfig(fail_with=CLI_LOGGED_OUT)))


def test_a_lost_connection_is_infra() -> None:
    def drop(request: httpx2.Request) -> httpx2.Response:
        raise httpx2.ConnectError("connection refused", request=request)

    with pytest.raises(LLMError):
        _ask(_client(drop))


# ------------------------------------------------------------ cache usage


def test_missing_cache_usage_is_logged_once(caplog: pytest.LogCaptureFixture) -> None:
    def no_cache_fields(request: httpx2.Request) -> httpx2.Response:
        usage = {"input_tokens": 10, "output_tokens": 1}
        return httpx2.Response(
            200, headers={"content-type": "text/event-stream"}, content=_sse(usage)
        )

    llm = _client(no_cache_fields)
    with caplog.at_level(logging.WARNING, logger="pharma_eval.agent.llm"):
        first = _ask(llm)
        _ask(llm)
    assert first.usage.cache_read_input_tokens == 0
    warnings = [r for r in caplog.records if "cost_usd" in r.getMessage()]
    assert len(warnings) == 1
    assert "cache_read_input_tokens" in warnings[0].getMessage()


def test_full_cache_usage_logs_nothing(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.WARNING, logger="pharma_eval.agent.llm"):
        _ask(_client(_ok))
    assert not caplog.records


# ------------------------------------------------------------ the gateway


def _harness(root: Path) -> HarnessConfig:
    return load_harness_config(root / "eval/config/harness.yaml")


def test_gateway_from_env(root: Path) -> None:
    env = {"DATABRICKS_HOST": f"https://{HOST}/", "DATABRICKS_CONFIG_PROFILE": PROFILE}
    gateway = Gateway.from_env(_harness(root), env)
    assert gateway == Gateway(host=HOST, profile=PROFILE)
    assert gateway.base_url == f"https://{HOST}/ai-gateway/anthropic"
    with pytest.raises(ConfigError, match="DATABRICKS_CONFIG_PROFILE"):
        Gateway.from_env(_harness(root), {"DATABRICKS_HOST": HOST})


def test_harness_names_the_gateway_endpoint(root: Path) -> None:
    harness = _harness(root)
    assert harness.llm.endpoint == ENDPOINT
    assert harness.model == "claude-opus-5-5"
    assert HarnessConfig().llm.endpoint == ENDPOINT


def test_sign_in_check_stops_a_profile_that_cannot_sign_in() -> None:
    gateway = Gateway(host=HOST, profile=PROFILE)
    auth = DatabricksTokenAuth(FakeConfig(ValueError("token expired")), PROFILE)
    with pytest.raises(ConfigError) as exc:
        gateway.check_sign_in(auth)
    assert f"databricks auth login --profile {PROFILE}" in str(exc.value)


def test_sign_in_check_only_logs_a_lost_network(
    caplog: pytest.LogCaptureFixture,
) -> None:
    gateway = Gateway(host=HOST, profile=PROFILE)
    auth = DatabricksTokenAuth(
        FakeConfig(requests.ConnectionError("reset by peer")), PROFILE
    )
    with caplog.at_level(logging.WARNING, logger="pharma_eval.agent.llm"):
        gateway.check_sign_in(auth)
    assert "reset by peer" in caplog.text


def test_sign_in_check_only_logs_a_cli_without_network(
    caplog: pytest.LogCaptureFixture,
) -> None:
    gateway = Gateway(host=HOST, profile=PROFILE)
    auth = DatabricksTokenAuth(FakeConfig(CLI_OFFLINE), PROFILE)
    with caplog.at_level(logging.WARNING, logger="pharma_eval.agent.llm"):
        gateway.check_sign_in(auth)
    assert "no such host" in caplog.text


def test_sign_in_check_passes_and_keeps_no_token() -> None:
    config = FakeConfig()
    gateway = Gateway(host=HOST, profile=PROFILE)
    gateway.check_sign_in(DatabricksTokenAuth(config, PROFILE))
    assert config.calls == 1


# ------------------------------------------------------------ real SDK sign-in

# Stands in for the Databricks CLI. It answers the SDK's version probe, then does
# what the mode file says for `databricks auth token`.
# A stand-in for the Databricks CLI. It answers `version --output json` with the
# contents of <cli>.version, writes the arguments of a token call to <cli>.args, and
# answers the token call as <cli>.mode says.
FAKE_CLI = """#!/bin/sh
case "$*" in
  version*) cat "$0.version"; exit 0 ;;
esac
echo "$*" > "$0.args"
case "$(cat "$0.mode")" in
  ok) echo '{"access_token": "cli-token", "token_type": "Bearer",
             "expiry": "2099-01-01T00:00:00Z"}' ;;
  unknown-host)
    echo "Error: dial tcp: lookup adb-1.azuredatabricks.net: no such host" >&2
    exit 1 ;;
  offline)
    echo "Error: dial tcp 20.1.2.3:443: connect: network is unreachable" >&2
    exit 1 ;;
  *) echo "Error: refresh token is invalid" >&2; exit 1 ;;
esac
"""
# A CLI new enough for `auth token --profile`, from v0.207.1, and too old for
# --force-refresh, from v0.296.0.
CLI_VERSION = '{"Major": 0, "Minor": 270, "Patch": 0}'


def _cli_profile(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    mode: str,
    *,
    version: str = CLI_VERSION,
    profile_host: str = HOST,
) -> Path:
    """A databrickscfg with one `databricks auth login` profile backed by
    FAKE_CLI, and a shell that also holds three other ways to sign in. Returns
    the fake CLI's path.

    The SDK's host metadata probe is stubbed to fail, so nothing reaches the
    network. The SDK treats that probe as best effort and goes on from the profile.
    """

    def no_metadata(host: str, **kwargs: object) -> object:
        raise ValueError(f"no host metadata for {host} in tests")

    monkeypatch.setattr(sdk_config, "get_host_metadata", no_metadata)
    cli = tmp_path / "databricks"
    cli.write_text(FAKE_CLI)
    cli.chmod(0o755)
    (tmp_path / "databricks.mode").write_text(mode)
    (tmp_path / "databricks.version").write_text(version)
    cfg = tmp_path / "databrickscfg"
    cfg.write_text(
        f"[{PROFILE}]\nhost = https://{profile_host}\nauth_type = databricks-cli\n"
        f"databricks_cli_path = {cli}\n"
    )
    monkeypatch.setenv("DATABRICKS_CONFIG_FILE", str(cfg))
    monkeypatch.setenv("DATABRICKS_TOKEN", "dapi-stray-shell-token")
    monkeypatch.setenv("DATABRICKS_CLIENT_ID", "stray-client")
    monkeypatch.setenv("DATABRICKS_CLIENT_SECRET", "stray-secret")
    monkeypatch.setenv("DATABRICKS_AUTH_TYPE", "oauth-m2m")
    return cli


def test_the_gateway_signs_in_only_with_the_profile(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cli = _cli_profile(tmp_path, monkeypatch, "ok")
    auth = Gateway(host=HOST, profile=PROFILE).auth()
    assert auth.token_headers() == {"Authorization": "Bearer cli-token"}
    # The token is for the profile, whatever host the shell names.
    assert Path(f"{cli}.args").read_text().split() == [
        "auth",
        "token",
        "--profile",
        PROFILE,
    ]


def test_an_old_cli_gets_its_token_by_host(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # A CLI before v0.207.1 has no --profile. The SDK cannot parse a version
    # line that is not JSON, so it takes the same path.
    cli = _cli_profile(tmp_path, monkeypatch, "ok", version="Databricks CLI v0.200.0")
    auth = Gateway(host=HOST, profile=PROFILE).auth()
    assert auth.token_headers() == {"Authorization": "Bearer cli-token"}
    assert Path(f"{cli}.args").read_text().split() == [
        "auth",
        "token",
        "--host",
        f"https://{HOST}",
    ]


def test_a_gateway_profile_that_is_logged_out_says_how_to_log_in(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _cli_profile(tmp_path, monkeypatch, "logged-out")
    with pytest.raises(ConfigError) as exc:
        Gateway(host=HOST, profile=PROFILE).auth()
    assert f"databricks auth login --profile {PROFILE}" in str(exc.value)
    assert "network" not in str(exc.value)


def test_a_gateway_profile_without_network_says_it_may_be_the_network(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _cli_profile(tmp_path, monkeypatch, "offline")
    with pytest.raises(ConfigError, match="looks like a network failure"):
        Gateway(host=HOST, profile=PROFILE).auth()


def test_a_gateway_profile_whose_host_does_not_resolve_says_to_check_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _cli_profile(tmp_path, monkeypatch, "unknown-host")
    with pytest.raises(ConfigError) as exc:
        Gateway(host=HOST, profile=PROFILE).auth()
    message = str(exc.value)
    assert "a host name does not resolve" in message
    assert f"Check the host name {HOST}. If it is right" in message


def test_an_unknown_host_names_both_hosts_when_they_differ(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # A new CLI looks up the profile's host and an old one the gateway's.
    other = "adb-2.azuredatabricks.net"
    _cli_profile(tmp_path, monkeypatch, "unknown-host", profile_host=other)
    with pytest.raises(ConfigError) as exc:
        Gateway(host=HOST, profile=PROFILE).auth()
    assert (
        f"Check the profile's host {other} and the gateway host {HOST}. If both "
        "are right" in str(exc.value)
    )


def test_a_percent_sign_in_the_profile_is_plain_text(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Interpolation would raise InterpolationSyntaxError on a lone %.
    _cli_profile(tmp_path, monkeypatch, "ok")
    cfg = tmp_path / "databrickscfg"
    cfg.write_text(cfg.read_text() + "note = 100% ok\n")
    assert _profile_settings(PROFILE)["note"] == "100% ok"
    Gateway(host=HOST, profile=PROFILE).auth()


def test_a_missing_databricks_cli_says_to_install_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cli = _cli_profile(tmp_path, monkeypatch, "ok")
    cli.unlink()
    with pytest.raises(ConfigError, match="the CLI was not found"):
        Gateway(host=HOST, profile=PROFILE).auth()


def test_the_cli_path_env_var_wins_over_the_profile(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The SDK runs DATABRICKS_CLI_PATH ahead of the profile's databricks_cli_path.
    cli = _cli_profile(tmp_path, monkeypatch, "ok")
    monkeypatch.setenv("DATABRICKS_CLI_PATH", str(tmp_path / "no-such-cli"))
    with pytest.raises(ConfigError, match="the CLI was not found") as exc:
        Gateway(host=HOST, profile=PROFILE).auth()
    assert "DATABRICKS_CLI_PATH" in str(exc.value)
    # A working CLI in the env var covers a profile path that is gone. The fake
    # CLI reads its mode and version files from beside itself.
    moved = tmp_path / "env-bin"
    moved.mkdir()
    for name in ("databricks", "databricks.mode", "databricks.version"):
        (tmp_path / name).rename(moved / name)
    assert not cli.exists()
    monkeypatch.setenv("DATABRICKS_CLI_PATH", str(moved / "databricks"))
    Gateway(host=HOST, profile=PROFILE).auth()


def test_a_missing_cli_on_path_says_to_install_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # A profile with no databricks_cli_path, and no databricks on PATH.
    _cli_profile(tmp_path, monkeypatch, "ok")
    cfg = tmp_path / "databrickscfg"
    cfg.write_text(f"[{PROFILE}]\nhost = https://{HOST}\nauth_type = databricks-cli\n")
    empty = tmp_path / "empty-bin"
    empty.mkdir()
    monkeypatch.setenv("PATH", str(empty))
    with pytest.raises(ConfigError, match="the CLI was not found"):
        Gateway(host=HOST, profile=PROFILE).auth()


def test_a_profile_for_another_host_logs_a_warning(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    other = "adb-2.azuredatabricks.net"
    _cli_profile(tmp_path, monkeypatch, "ok", profile_host=other)
    with caplog.at_level(logging.WARNING, logger="pharma_eval.agent.llm"):
        Gateway(host=HOST, profile=PROFILE).auth()
    assert f"is for {other}, but the gateway is on {HOST}" in caplog.text
    # An old CLI asks for a token by --host, so the warning covers both CLIs.
    assert f"An older CLI asks for a token for {HOST}" in caplog.text


def test_a_profile_for_the_same_host_logs_nothing(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    # The same host, written with a trailing slash and in upper case.
    _cli_profile(tmp_path, monkeypatch, "ok", profile_host=f"{HOST.upper()}/")
    with caplog.at_level(logging.WARNING, logger="pharma_eval.agent.llm"):
        Gateway(host=HOST, profile=PROFILE).auth()
    assert "but the gateway is on" not in caplog.text


@pytest.mark.parametrize(
    ("written", "bare"),
    [
        (f"https://{HOST}", HOST),
        (f"{HOST.upper()}.", HOST),
        (f"https://{HOST}:443/", HOST),
        (f"{HOST}:443", HOST),
        (f"{HOST}?o=1", HOST),
        (f"https://{HOST}/?o=1#x", HOST),
    ],
)
def test_bare_host_drops_scheme_port_path_and_query(written: str, bare: str) -> None:
    assert _bare_host(written) == bare


def test_a_profile_host_with_a_port_logs_nothing(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    _cli_profile(tmp_path, monkeypatch, "ok", profile_host=f"{HOST}:443")
    with caplog.at_level(logging.WARNING, logger="pharma_eval.agent.llm"):
        Gateway(host=HOST, profile=PROFILE).auth()
    assert "but the gateway is on" not in caplog.text


# ------------------------------------------------------------ dry run


def test_preview_builds_the_request_without_signing_in() -> None:
    llm = AnthropicMessagesClient.for_preview(
        Gateway(host=HOST, profile=PROFILE),
        model=ENDPOINT,
        max_tokens=1024,
        effort="high",
    )
    preview = llm.preview(
        system="sys",
        messages=[{"role": "user", "content": "hi"}],
        tags={"purpose": "check"},
    )
    assert preview.method == "POST"
    assert preview.url == f"https://{HOST}{AI_GATEWAY_PATH}/v1/messages"
    # The SDK sends its key as a bearer token, so the one credential header is
    # Authorization, which the Databricks token replaces.
    assert preview.headers["authorization"] == "<redacted>"
    assert "x-api-key" not in preview.headers
    assert json.loads(preview.headers[REQUEST_TAGS_HEADER.lower()]) == {
        "purpose": "check"
    }
    assert preview.body["model"] == ENDPOINT
    assert preview.body["thinking"]["type"] == "adaptive"


def test_gateway_check_dry_run_prints_the_request(
    root: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv("DATABRICKS_HOST", HOST)
    monkeypatch.setenv("DATABRICKS_CONFIG_PROFILE", PROFILE)
    monkeypatch.setenv("ANTHROPIC_API_KEY", ANTHROPIC_KEY)

    def no_sign_in(self: Gateway) -> None:
        raise AssertionError("a dry run signed in")

    monkeypatch.setattr(Gateway, "auth", no_sign_in)
    code = cli.main(
        ["gateway-check", "--dry-run", "--config-dir", str(root / "eval/config")]
    )
    out = capsys.readouterr().out
    assert code == 0
    assert f"POST https://{HOST}{AI_GATEWAY_PATH}/v1/messages" in out
    assert "authorization: <redacted>" in out
    assert ENDPOINT in out
    assert ANTHROPIC_KEY not in out
    assert f"profile {PROFILE}" in out


def test_gateway_check_prints_the_reply(
    root: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv("DATABRICKS_HOST", HOST)
    monkeypatch.setenv("DATABRICKS_CONFIG_PROFILE", PROFILE)
    monkeypatch.setattr(
        AnthropicMessagesClient,
        "for_gateway",
        lambda *args, **kwargs: _client(_ok),
    )
    code = cli.main(["gateway-check", "--config-dir", str(root / "eval/config")])
    out = capsys.readouterr().out
    assert code == 0
    assert "stop_reason: end_turn" in out
    assert "text: 'OK'" in out
    assert "cost_usd: " in out


def test_a_refused_check_exits_as_a_config_error(
    root: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv("DATABRICKS_HOST", HOST)
    monkeypatch.setenv("DATABRICKS_CONFIG_PROFILE", PROFILE)
    monkeypatch.setattr(
        AnthropicMessagesClient,
        "for_gateway",
        lambda *args, **kwargs: _client(_status(404)),
    )
    code = cli.main(["gateway-check", "--config-dir", str(root / "eval/config")])
    assert code == cli.EXIT_CONFIG
    assert "model request refused" in capsys.readouterr().err


def test_a_gateway_outage_in_the_check_exits_as_infra(
    root: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv("DATABRICKS_HOST", HOST)
    monkeypatch.setenv("DATABRICKS_CONFIG_PROFILE", PROFILE)
    monkeypatch.setattr(
        AnthropicMessagesClient,
        "for_gateway",
        lambda *args, **kwargs: _client(_status(503)),
    )
    code = cli.main(["gateway-check", "--config-dir", str(root / "eval/config")])
    assert code == cli.EXIT_INFRA
    assert "model call failed with an infra error" in capsys.readouterr().err


def test_a_gateway_outage_while_grading_exits_as_infra(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    def outage(args: object) -> int:
        raise LLMError("APIConnectionError: connection reset")

    monkeypatch.setattr(score_cli, "cmd_grade", outage)
    code = score_cli.main(["grade", "--results-dir", str(tmp_path)])
    assert code == score_cli.EXIT_INFRA
    assert "model call failed with an infra error" in capsys.readouterr().err


# ------------------------------------------------------------ runner


class RefusingLLM:
    def __init__(self) -> None:
        self.calls = 0

    def create(self, **kwargs: object) -> object:
        self.calls += 1
        raise LLMRequestError("PermissionDeniedError: 403")


def _runner(root: Path, tmp_path: Path, llm: object) -> Runner:
    return Runner(
        results_dir=tmp_path,
        harness=HarnessConfig(),
        arm_prompts={Arm.WAREHOUSE: "warehouse"},
        registries={Arm.WAREHOUSE: ToolRegistry()},
        principals=load_principals(root / "eval/config/principals.yaml"),
        llm=llm,  # type: ignore[arg-type]
        as_of="2026-10-01",
    )


def test_a_refused_request_is_written_then_stops_the_batch(
    root: Path, tmp_path: Path
) -> None:
    questions = load_questions(root / "eval/questions/questions.yaml")
    schedule = [
        RunSpec("B1", Arm.WAREHOUSE, questions.by_id(qid), 1) for qid in ("Q1", "Q2")
    ]
    llm = RefusingLLM()
    runner = _runner(root, tmp_path, llm)
    printed: list[RunRecord] = []
    with pytest.raises(LLMRequestError):
        runner.run_all(schedule, on_record=printed.append)
    # One attempt, no retries, and the second run never started.
    assert llm.calls == 1
    [record] = read_runs(runner.runs_path)
    assert printed == [record]
    assert record.run_id == "B1_W_Q1_r1"
    assert record.infra_error == "LLMRequestError: PermissionDeniedError: 403"
    assert (tmp_path / record.transcript_path).exists()


def test_each_model_call_is_tagged_with_its_run(root: Path, tmp_path: Path) -> None:
    question = load_questions(root / "eval/questions/questions.yaml").by_id("Q1")
    llm = ScriptedLLM([text_response("Done.")])
    _runner(root, tmp_path, llm).run_one(RunSpec("B1", Arm.WAREHOUSE, question, 1))
    assert llm.requests[0]["tags"] == {"run_id": "B1_W_Q1_r1", "arm": "W"}


# ------------------------------------------------------------ grader


def test_grader_uses_the_gateway_endpoint(
    root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("DATABRICKS_HOST", HOST)
    monkeypatch.setenv("DATABRICKS_CONFIG_PROFILE", PROFILE)
    models: list[str] = []

    def for_gateway(gateway: Gateway, **kwargs: Any) -> object:
        assert gateway == Gateway(host=HOST, profile=PROFILE)
        models.append(kwargs["model"])
        return object()

    monkeypatch.setattr(score_cli, "Gateway", Gateway)
    monkeypatch.setattr(AnthropicMessagesClient, "for_gateway", for_gateway)
    monkeypatch.setattr(score_cli.Grader, "from_dir", lambda llm, path: llm)
    config = ["--config-dir", str(root / "eval/config")]
    parser = score_cli.build_parser()
    score_cli._grader(parser.parse_args(["grade", "--results-dir", "x", *config]))
    score_cli._grader(
        parser.parse_args(
            ["grade", "--results-dir", "x", *config, "--grader-endpoint", "other"]
        )
    )
    assert models == [ENDPOINT, "other"]


def test_grader_calls_are_tagged(root: Path) -> None:
    reply = json.dumps(
        {"score": 1.0, "correct_facts": [], "missed_or_wrong": [], "rationale": "ok"}
    )
    llm = ScriptedLLM([text_response(reply)])
    Grader.from_dir(llm, root / "eval/grader").grade("Q?", "rule", {}, "A.")
    assert llm.requests[0]["tags"] == GRADER_TAGS == {"role": "grader"}
