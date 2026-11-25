"""The model client seam.

The agent loop and the grader call Claude only through LLMClient.

AnthropicMessagesClient calls the Anthropic Messages API through the Databricks AI
Gateway at https://<workspace host>/ai-gateway/anthropic. It uses no Anthropic API
key. Each HTTP attempt carries a fresh Databricks token from the operator's profile,
DATABRICKS_CONFIG_PROFILE. The role principals stay data-only. The client ignores
ANTHROPIC_CUSTOM_HEADERS, so a run sends the same request whatever shell starts it.

Errors split two ways:

- LLMError: a 429, a 5xx, a timeout or a dropped connection that is still there
  after the SDK's own retries. The runner records it as an infra error and tries
  the run again.
- LLMRequestError: any other 4xx, or a Databricks sign-in that fails for a reason
  other than the network. Every later call would fail the same way, so the batch
  stops.
- LLMContextTooLongError, a kind of LLMRequestError: a 400 or 413 whose text says
  the prompt is too long. Only this conversation is too big, so the agent loop ends
  the run there. Anywhere else, such as in the grader, it stops like any other
  refusal. A 413 without that text may be a body-size limit in the gateway or a
  proxy, which every run would hit, so it stays a plain LLMRequestError.
"""

from __future__ import annotations

import configparser
import json
import logging
import os
import shutil
from collections.abc import Generator, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol
from urllib.parse import urlsplit

import httpx2

from pharma_eval.agent.config import (
    DATABRICKS_PROFILE_ENV,
    ConfigError,
    HarnessConfig,
)
from pharma_eval.agent.cost import Usage
from pharma_eval.agent.infra import is_infra_failure

AI_GATEWAY_PATH = "/ai-gateway/anthropic"
REQUEST_TAGS_HEADER = "Databricks-Ai-Gateway-Request-Tags"
# The SDK needs an API key of its own to build a request. DatabricksTokenAuth
# replaces it with the Databricks token on every attempt. Passing it also stops the
# SDK from reading ANTHROPIC_API_KEY or an Anthropic credentials file.
UNUSED_API_KEY = "unused"
# The 4xx statuses the SDK retries itself. Every other 4xx means the request or the
# sign-in is wrong, and a retry cannot help.
RETRIED_CLIENT_STATUSES = frozenset({408, 409, 429})
CLIENT_ERROR = range(400, 500)
PAYLOAD_TOO_LARGE = 413
# The statuses that can mean the input is over the model's context window. Only
# the Messages API's text tells that apart from another bad request.
CONTEXT_TOO_LONG_STATUSES = frozenset({400, PAYLOAD_TOO_LARGE})
PROMPT_TOO_LONG = "prompt is too long"
CACHE_USAGE_FIELDS = ("cache_read_input_tokens", "cache_creation_input_tokens")
# Headers the Anthropic SDK adds to every request when it builds a client. A
# coding-agent shell can set it, and the runs must not carry its headers.
SDK_HEADERS_ENV = "ANTHROPIC_CUSTOM_HEADERS"
REDACTED = "<redacted>"
SECRET_HEADERS = frozenset({"authorization", "proxy-authorization", "x-api-key"})
# The gateway signs in with the operator's `databricks auth login` profile only.
# Naming the auth type stops the SDK from taking DATABRICKS_TOKEN,
# DATABRICKS_CLIENT_ID and DATABRICKS_CLIENT_SECRET, or DATABRICKS_AUTH_TYPE, from
# the shell ahead of the profile.
GATEWAY_AUTH_TYPE = "databricks-cli"
# Where the Databricks SDK and CLI read profiles from.
DATABRICKS_CONFIG_FILE_ENV = "DATABRICKS_CONFIG_FILE"
DEFAULT_DATABRICKS_CONFIG_FILE = "~/.databrickscfg"
# The CLI the SDK runs for a token. The env var wins over the profile's
# databricks_cli_path, and the CLI on PATH is the fallback.
DATABRICKS_CLI_PATH_ENV = "DATABRICKS_CLI_PATH"
DATABRICKS_CLI = "databricks"
# Go's text when a host name does not resolve: a wrong host, or no DNS at all.
UNKNOWN_HOST = "no such host"

log = logging.getLogger(__name__)


class LLMError(Exception):
    """The API call failed after the SDK's retries. The runner records it as infra."""


class LLMRequestError(Exception):
    """The gateway refused the request, or Databricks sign-in failed. Retrying the
    same request cannot help, so the batch stops."""


class LLMContextTooLongError(LLMRequestError):
    """The conversation no longer fits the model's context window. Only this run
    is affected, so the agent loop ends it as a failed run."""


class GatewayAuthError(Exception):
    """Getting a Databricks token for a gateway request failed."""


@dataclass
class LLMResponse:
    """One assistant message, with content blocks as plain dicts."""

    content: list[dict[str, Any]]
    stop_reason: str | None
    usage: Usage = field(default_factory=Usage)
    model: str = ""


class LLMClient(Protocol):
    def create(
        self,
        *,
        system: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        output_format: dict[str, Any] | None = None,
        tags: Mapping[str, str] | None = None,
    ) -> LLMResponse: ...


def usage_from_api(usage: Any) -> Usage:
    return Usage(
        input_tokens=usage.input_tokens or 0,
        output_tokens=usage.output_tokens or 0,
        cache_read_input_tokens=getattr(usage, "cache_read_input_tokens", None) or 0,
        cache_creation_input_tokens=getattr(usage, "cache_creation_input_tokens", None)
        or 0,
    )


def missing_cache_fields(usage: Any) -> list[str]:
    """The cache usage fields a response's usage block does not report."""
    return [name for name in CACHE_USAGE_FIELDS if getattr(usage, name, None) is None]


def request_tags_header(tags: Mapping[str, str]) -> dict[str, str]:
    """The AI Gateway request-tags header: one JSON object of string tags."""
    return {REQUEST_TAGS_HEADER: json.dumps(dict(tags), sort_keys=True)}


def redact_headers(headers: Mapping[str, str]) -> dict[str, str]:
    """The headers with every credential value replaced."""
    return {
        name: REDACTED if name.lower() in SECRET_HEADERS else value
        for name, value in headers.items()
    }


class DatabricksTokenAuth(httpx2.Auth):
    """Signs each HTTP attempt with a fresh token from a Databricks SDK config.

    The SDK config caches the token and refreshes it before it expires, so a long
    batch never sends an expired token. A sign-in failure raises GatewayAuthError.
    The Anthropic SDK wraps it in APIConnectionError and retries it like a network
    error. AnthropicMessagesClient then reads the cause to tell a lost network from
    a bad profile.
    """

    def __init__(self, config: Any, profile: str) -> None:
        self._config = config
        self.profile = profile

    def token_headers(self) -> dict[str, str]:
        try:
            return dict(self._config.authenticate())
        except (ValueError, OSError, RuntimeError) as exc:
            # DatabricksError and the requests errors are OSErrors. The SDK raises
            # ValueError for a profile it cannot use.
            raise GatewayAuthError(
                f"Databricks sign-in with profile {self.profile} failed: "
                f"{type(exc).__name__}: {exc}"
            ) from exc

    def auth_flow(
        self, request: httpx2.Request
    ) -> Generator[httpx2.Request, httpx2.Response]:
        request.headers.update(self.token_headers())
        yield request


class _PreviewAuth(httpx2.Auth):
    """Stands in for DatabricksTokenAuth in a dry run. It never gets a token."""

    def auth_flow(
        self, request: httpx2.Request
    ) -> Generator[httpx2.Request, httpx2.Response]:
        request.headers["Authorization"] = REDACTED
        yield request


class _RequestCapturedError(Exception):
    """Carries a request out of the dry-run transport, which never sends it."""

    def __init__(self, request: httpx2.Request) -> None:
        super().__init__("dry run: request not sent")
        self.request = request


def _bare_host(host: str) -> str:
    """A host name without scheme, port, path, query or trailing dot, in lower
    case."""
    text = host.strip()
    if "://" not in text:
        text = f"https://{text}"
    return (urlsplit(text).hostname or "").rstrip(".")


def _profile_settings(profile: str) -> Mapping[str, str] | None:
    """The profile's section of the Databricks config file, or None when the file
    or the profile is missing. Read the way the SDK reads it: no defaults section,
    and no interpolation, so a % in a value is plain text."""
    path = os.environ.get(DATABRICKS_CONFIG_FILE_ENV) or DEFAULT_DATABRICKS_CONFIG_FILE
    parser = configparser.ConfigParser(
        default_section="__no_defaults__", interpolation=None
    )
    try:
        parser.read(Path(path).expanduser(), encoding="utf-8")
    except configparser.Error:
        return None
    if not parser.has_section(profile):
        return None
    return dict(parser.items(profile))


def _cli_missing(settings: Mapping[str, str] | None) -> bool:
    """True when the CLI the SDK would run for a token is not there."""
    cli = (
        os.environ.get(DATABRICKS_CLI_PATH_ENV)
        or (settings or {}).get("databricks_cli_path")
        or DATABRICKS_CLI
    )
    return shutil.which(cli) is None


@contextmanager
def _env_hidden(name: str) -> Iterator[None]:
    """Unset one environment variable for the block, then restore it."""
    saved = os.environ.pop(name, None)
    try:
        yield
    finally:
        if saved is not None:
            os.environ[name] = saved


@dataclass(frozen=True)
class RequestPreview:
    """A request the client would send, with its credentials redacted."""

    method: str
    url: str
    headers: dict[str, str]
    body: dict[str, Any]


@dataclass(frozen=True)
class Gateway:
    """The Databricks AI Gateway for Anthropic models in one workspace."""

    host: str
    profile: str

    @classmethod
    def from_env(
        cls, harness: HarnessConfig, env: Mapping[str, str] | None = None
    ) -> Gateway:
        """The workspace host from harness.yaml's host_env and the operator's
        profile from DATABRICKS_CONFIG_PROFILE. Raises ConfigError for an unset
        one."""
        env = os.environ if env is None else env
        profile = env.get(DATABRICKS_PROFILE_ENV)
        if not profile:
            raise ConfigError(
                f"environment variable {DATABRICKS_PROFILE_ENV} is not set. The model "
                "calls go through the Databricks AI Gateway as that profile."
            )
        return cls(host=harness.databricks_host(env), profile=profile)

    @property
    def base_url(self) -> str:
        return f"https://{self.host}{AI_GATEWAY_PATH}"

    def auth(self) -> DatabricksTokenAuth:
        """Token auth for the operator's profile and nothing else. Raises
        ConfigError when the profile cannot sign in.

        The SDK gets the first token while it builds the config, so a lost network
        fails here too. The message says so, since the profile may be fine. A
        missing Databricks CLI and a host that does not resolve get messages of
        their own. A profile for another workspace host only logs a warning. A CLI
        of 0.207.1 or newer gets its token by --profile, for the profile's host,
        which the gateway on this host is likely to refuse with a 401. An older CLI
        gets it by --host, for this host, which needs a login for this host.
        """
        from databricks.sdk.core import Config

        settings = _profile_settings(self.profile)
        self._warn_other_host(settings)
        try:
            config = Config(
                host=f"https://{self.host}",
                profile=self.profile,
                auth_type=GATEWAY_AUTH_TYPE,
            )
        except ValueError as exc:
            text = str(exc).lower()
            # The auth type is pinned to the CLI, so a missing CLI is the cause
            # whatever the SDK's text says. It words this differently for a
            # missing databricks_cli_path and a CLI missing from PATH.
            if _cli_missing(settings):
                raise ConfigError(
                    f"Databricks profile {self.profile} signs in through the "
                    "Databricks CLI, and the CLI was not found. Install it, or "
                    f"set {DATABRICKS_CLI_PATH_ENV} or databricks_cli_path in the "
                    "profile, then run `databricks auth login --profile "
                    f"{self.profile}` and start again."
                ) from exc
            if UNKNOWN_HOST in text:
                raise ConfigError(
                    f"Databricks profile {self.profile} could not get a token, "
                    f"because a host name does not resolve: {exc}. "
                    f"{self._hosts_to_check(settings)}"
                ) from exc
            if is_infra_failure(exc):
                raise ConfigError(
                    f"Databricks profile {self.profile} could not get a token, and "
                    f"the error looks like a network failure: {exc}. Check the "
                    "connection to the workspace, then start again."
                ) from exc
            raise ConfigError(
                f"Databricks profile {self.profile} cannot be used: {exc}. It must "
                f"be a `databricks auth login` profile. Run `databricks auth login "
                f"--profile {self.profile}`, then start again."
            ) from exc
        return DatabricksTokenAuth(config, self.profile)

    def _other_host(self, settings: Mapping[str, str] | None) -> str | None:
        """The profile's host when it differs from the gateway's, else None."""
        profile_host = _bare_host((settings or {}).get("host", ""))
        if profile_host and profile_host != _bare_host(self.host):
            return profile_host
        return None

    def _hosts_to_check(self, settings: Mapping[str, str] | None) -> str:
        """Which host names to check. A new CLI looks up the profile's host, and an
        older one looks up the gateway's."""
        gateway_host = _bare_host(self.host)
        other = self._other_host(settings)
        then = "check the network, then start again."
        if other is None:
            return f"Check the host name {gateway_host}. If it is right, {then}"
        return (
            f"Check the profile's host {other} and the gateway host "
            f"{gateway_host}. If both are right, {then}"
        )

    def _warn_other_host(self, settings: Mapping[str, str] | None) -> None:
        other = self._other_host(settings)
        if other is not None:
            log.warning(
                "Databricks profile %s is for %s, but the gateway is on %s. A "
                "Databricks CLI of 0.207.1 or newer gets its token for the "
                "profile's host, which the gateway is likely to refuse with a "
                "401. An older CLI asks for a token for %s, which needs a "
                "login for that host. Point %s at a profile for %s.",
                self.profile,
                other,
                self.host,
                self.host,
                DATABRICKS_PROFILE_ENV,
                self.host,
            )

    def check_sign_in(self, auth: DatabricksTokenAuth) -> None:
        """Get one token before any model call, and drop it.

        A profile that cannot sign in raises ConfigError, so the batch stops before
        it starts. A network failure is only logged. The runs meet it as an
        LLMError and are tried again.
        """
        try:
            auth.token_headers()
        except GatewayAuthError as exc:
            if is_infra_failure(exc.__cause__ or exc):
                log.warning("the Databricks sign-in check failed: %s", exc)
                return
            raise ConfigError(
                f"{exc}. Run `databricks auth login --profile {self.profile}`, "
                "then start again."
            ) from exc

    def sdk_client(
        self,
        auth: httpx2.Auth,
        *,
        max_retries: int = 5,
        transport: httpx2.BaseTransport | None = None,
    ) -> Any:
        """An anthropic.Anthropic client that sends every request to the gateway.

        The SDK reads ANTHROPIC_CUSTOM_HEADERS only while it builds the client, so
        hiding it for that step keeps its headers off every request.
        """
        import anthropic

        http_kwargs: dict[str, Any] = {"auth": auth}
        if transport is not None:
            http_kwargs["transport"] = transport
        with _env_hidden(SDK_HEADERS_ENV):
            return anthropic.Anthropic(
                api_key=UNUSED_API_KEY,
                base_url=self.base_url,
                http_client=anthropic.DefaultHttpxClient(**http_kwargs),
                max_retries=max_retries,
            )


def _auth_failure(exc: BaseException) -> GatewayAuthError | None:
    current: BaseException | None = exc
    while current is not None:
        if isinstance(current, GatewayAuthError):
            return current
        current = current.__cause__
    return None


class AnthropicMessagesClient:
    """Streams one Messages API call and returns the final message.

    Settings match the original runs: adaptive thinking with summarized display,
    effort from the harness config, and top-level prompt caching. There is no forced
    tool choice and no prefill. The SDK retries 408, 409, 429, 5xx and connection
    errors itself.

    model is the name the request sends: the gateway endpoint, harness.yaml
    llm.endpoint. The results record harness.yaml model instead.
    """

    def __init__(
        self,
        model: str,
        max_tokens: int,
        effort: str,
        *,
        client: Any,
        thinking_display: str = "summarized",
    ) -> None:
        self._client = client
        self.model = model
        self.max_tokens = max_tokens
        self.effort = effort
        self.thinking_display = thinking_display
        self._warned_missing: set[str] = set()

    @classmethod
    def for_gateway(
        cls,
        gateway: Gateway,
        *,
        model: str,
        max_tokens: int,
        effort: str,
        thinking_display: str = "summarized",
        max_retries: int = 5,
        check_sign_in: bool = True,
        transport: httpx2.BaseTransport | None = None,
    ) -> AnthropicMessagesClient:
        """A client for the gateway, signed in as the gateway's profile.

        With check_sign_in, it gets one token first, so a bad profile stops the
        batch before the first run. transport, when given, carries every request.
        """
        auth = gateway.auth()
        if check_sign_in:
            gateway.check_sign_in(auth)
        return cls(
            model=model,
            max_tokens=max_tokens,
            effort=effort,
            thinking_display=thinking_display,
            client=gateway.sdk_client(
                auth, max_retries=max_retries, transport=transport
            ),
        )

    def request_kwargs(
        self,
        *,
        system: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        output_format: dict[str, Any] | None = None,
        tags: Mapping[str, str] | None = None,
    ) -> dict[str, Any]:
        """The keyword arguments create passes to messages.stream."""
        output_config: dict[str, Any] = {"effort": self.effort}
        if output_format is not None:
            output_config["format"] = output_format
        kwargs: dict[str, Any] = {
            "model": self.model,
            "max_tokens": self.max_tokens,
            "system": system,
            "messages": messages,
            "thinking": {"type": "adaptive", "display": self.thinking_display},
            "output_config": output_config,
            "cache_control": {"type": "ephemeral"},
        }
        if tools:
            kwargs["tools"] = tools
        if tags:
            kwargs["extra_headers"] = request_tags_header(tags)
        return kwargs

    def create(
        self,
        *,
        system: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        output_format: dict[str, Any] | None = None,
        tags: Mapping[str, str] | None = None,
    ) -> LLMResponse:
        import anthropic

        kwargs = self.request_kwargs(
            system=system,
            messages=messages,
            tools=tools,
            output_format=output_format,
            tags=tags,
        )
        try:
            with self._client.messages.stream(**kwargs) as stream:
                message = stream.get_final_message()
        except anthropic.APIStatusError as exc:
            raise self._status_error(exc) from exc
        except anthropic.APIError as exc:
            raise self._transport_error(exc) from exc
        self._warn_missing_cache_usage(message.usage)
        return LLMResponse(
            content=[
                block.model_dump(mode="json", exclude_none=True)
                for block in message.content
            ],
            stop_reason=message.stop_reason,
            usage=usage_from_api(message.usage),
            model=message.model,
        )

    def _status_error(self, exc: Any) -> Exception:
        status = exc.status_code
        text = f"{type(exc).__name__}: {exc}"
        if status in CONTEXT_TOO_LONG_STATUSES and PROMPT_TOO_LONG in text.lower():
            return LLMContextTooLongError(text)
        if status in CLIENT_ERROR and status not in RETRIED_CLIENT_STATUSES:
            return LLMRequestError(f"{text}{self._hint(status)}")
        return LLMError(text)

    def _transport_error(self, exc: BaseException) -> Exception:
        auth = _auth_failure(exc)
        if auth is not None and not is_infra_failure(auth.__cause__ or auth):
            return LLMRequestError(str(auth))
        return LLMError(f"{type(exc).__name__}: {exc}")

    def _hint(self, status: int) -> str:
        match status:
            case 401:
                return ". Databricks rejected the token; sign in again."
            case 403:
                return f". The signed-in identity may not query {self.model}."
            case 404:
                return (
                    f". The gateway has no model {self.model}. Check harness.yaml "
                    "llm.endpoint, and that AI Gateway is on in the account previews."
                )
            case 413:
                return (
                    ". The gateway or a proxy in front of it refused the request "
                    "body as too large."
                )
            case _:
                return ""

    def _warn_missing_cache_usage(self, usage: Any) -> None:
        """Log once per field that the gateway left out, so cost_usd may be low."""
        missing = [
            name
            for name in missing_cache_fields(usage)
            if name not in self._warned_missing
        ]
        if not missing:
            return
        self._warned_missing.update(missing)
        log.warning(
            "the response from %s has no %s in its usage, so cost_usd counts those "
            "tokens as 0. Check the cost in the Databricks usage tables.",
            self.model,
            " or ".join(missing),
        )

    def preview(
        self,
        *,
        system: str,
        messages: list[dict[str, Any]],
        tags: Mapping[str, str] | None = None,
    ) -> RequestPreview:
        """The request create would send, built by the SDK but never sent."""
        import anthropic

        kwargs = self.request_kwargs(system=system, messages=messages, tags=tags)
        try:
            with self._client.messages.stream(**kwargs) as stream:
                stream.get_final_message()
        except anthropic.APIConnectionError as exc:
            captured = exc.__cause__
            if not isinstance(captured, _RequestCapturedError):
                raise
            request = captured.request
            return RequestPreview(
                method=request.method,
                url=str(request.url),
                headers=redact_headers(dict(request.headers)),
                body=json.loads(request.content),
            )
        raise RuntimeError("the dry-run transport sent a request")

    @classmethod
    def for_preview(
        cls,
        gateway: Gateway,
        *,
        model: str,
        max_tokens: int,
        effort: str,
        thinking_display: str = "summarized",
    ) -> AnthropicMessagesClient:
        """A client whose requests stop before they leave the process. It never
        signs in."""

        def capture(request: httpx2.Request) -> httpx2.Response:
            raise _RequestCapturedError(request)

        client = gateway.sdk_client(
            _PreviewAuth(), max_retries=0, transport=httpx2.MockTransport(capture)
        )
        return cls(
            model=model,
            max_tokens=max_tokens,
            effort=effort,
            thinking_display=thinking_display,
            client=client,
        )
