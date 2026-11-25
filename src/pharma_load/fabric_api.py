"""The transport for the Fabric REST API (``https://api.fabric.microsoft.com/v1``).

One azure-core pipeline sends every call: ``RetryPolicy`` first, then a
``BearerTokenCredentialPolicy`` for the Fabric scope. Both come from an
``AzureAuth``, so tests pass a fake credential and a replay transport.

List calls follow ``continuationUri`` through ``azure.core.paging.ItemPaged``.
A 202 is a long-running operation: the client polls its ``Location``, waits
each ``Retry-After``, raises on ``Failed`` or after ``poll_timeout_s``, and
reads ``/result`` only when asked. Retries and polls sleep through the
injected ``sleep``, so tests never wait.

Every failure raises ``FabricApiError``, a ``LoadError``. Bodies are parsed
into frozen Pydantic models, and one that does not fit raises. The item
operations live in ``fabric_items``. Dry runs are the callers' job.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Any, Literal, Protocol

from azure.core import PipelineClient
from azure.core.exceptions import AzureError
from azure.core.paging import ItemPaged
from azure.core.pipeline import PipelineResponse
from azure.core.pipeline.policies import BearerTokenCredentialPolicy, RetryPolicy
from azure.core.pipeline.transport import HttpTransport
from azure.core.rest import HttpRequest, HttpResponse
from pydantic import BaseModel, ConfigDict, JsonValue, ValidationError
from pydantic.alias_generators import to_camel

from pharma_load.azure_auth import AzureAuth
from pharma_load.report import LoadError

FABRIC_API = "https://api.fabric.microsoft.com/v1"
FABRIC_SCOPE = "https://api.fabric.microsoft.com/.default"


class FabricApiError(LoadError):
    """A Fabric call failed. ``status`` is None when no response came back."""

    def __init__(
        self, message: str, *, status: int | None = None, error_code: str | None = None
    ) -> None:
        super().__init__(message)
        self.status = status
        self.error_code = error_code


class FabricNotFoundError(FabricApiError):
    """Fabric answered 404."""


class FabricConflictError(FabricApiError):
    """Fabric answered 409, such as a principal that already has a role."""


class FabricModel(BaseModel):
    """A Fabric body: frozen, camelCase on the wire, unknown fields ignored."""

    model_config = ConfigDict(frozen=True, extra="ignore", alias_generator=to_camel)


class ErrorDetail(FabricModel):
    error_code: str
    message: str = ""
    request_id: str | None = None


class Operation(FabricModel):
    status: Literal["Undefined", "NotStarted", "Running", "Succeeded", "Failed"]
    percent_complete: int | None = None
    error: ErrorDetail | None = None


class Page[M: BaseModel](FabricModel):
    """One page of a list call. ``list_all`` follows ``continuationUri``."""

    value: list[M]
    continuation_token: str | None = None
    continuation_uri: str | None = None


class _HasName(Protocol):
    @property
    def display_name(self) -> str: ...


def parse[M: BaseModel](model: type[M], response: HttpResponse) -> M:
    """Parse a response body into ``model``. A body that does not fit raises."""
    try:
        return model.model_validate_json(response.content)
    except ValidationError as error:
        request = response.request
        raise FabricApiError(
            f"{request.method} {request.url} returned a malformed "
            f"{model.__name__} body: {error}",
            status=response.status_code,
        ) from error


def one_named[N: _HasName](items: Iterable[N], name: str, what: str) -> N | None:
    """The item whose ``display_name`` is ``name``, None for none. Two raise."""
    matches = [item for item in items if item.display_name == name]
    if len(matches) > 1:
        raise FabricApiError(f"{len(matches)} {what} named {name!r}")
    return matches[0] if matches else None


class _InjectedSleepRetry(RetryPolicy[HttpRequest, HttpResponse]):
    """azure-core's ``RetryPolicy``, sleeping through ``sleep`` not the transport."""

    def __init__(self, sleep: Callable[[float], None], **kwargs: Any) -> None:  # noqa: ANN401
        super().__init__(**kwargs)
        self._sleep = sleep

    def sleep(
        self,
        settings: dict[str, Any],
        transport: HttpTransport[Any, Any],
        response: PipelineResponse[Any, Any] | None = None,
    ) -> None:
        after = self.get_retry_after(response) if response else None
        delay = after or self.get_backoff_time(settings)
        if delay > 0:
            self._sleep(delay)


@dataclass(frozen=True)
class Pacing:
    """How the client retries and waits. Tests pass a fake ``sleep`` and ``clock``."""

    sleep: Callable[[float], None] = time.sleep
    clock: Callable[[], float] = time.monotonic
    retry_total: int = 3
    poll_timeout_s: float = 1800.0
    default_poll_s: float = 5.0


class FabricClient:
    """Fabric REST calls over one azure-core pipeline.

    Each ``path`` is relative to ``FABRIC_API`` and starts with ``/``.
    """

    def __init__(self, auth: AzureAuth, pacing: Pacing | None = None) -> None:
        self._pacing = pacing or Pacing()
        self._retry = _InjectedSleepRetry(
            self._pacing.sleep, retry_total=self._pacing.retry_total
        )
        policies = [
            self._retry,
            BearerTokenCredentialPolicy(auth.credential, FABRIC_SCOPE),
        ]
        self._client = PipelineClient[HttpRequest, HttpResponse](
            FABRIC_API, policies=policies, transport=auth.transport
        )

    def send(self, method: str, path: str, body: JsonValue = None) -> HttpResponse:
        """Send one request. A status of 400 or more raises."""
        return self._send(method, f"{FABRIC_API}{path}", body)

    def list_all[M: BaseModel](self, page: type[Page[M]], path: str) -> list[M]:
        """Every ``value`` item of a list call, across all pages."""
        url = f"{FABRIC_API}{path}"

        def get_next(next_url: str | None) -> HttpResponse:
            return self._send("GET", next_url or url)

        def extract(response: HttpResponse) -> tuple[str | None, list[M]]:
            parsed = parse(page, response)
            if parsed.continuation_token and not parsed.continuation_uri:
                raise FabricApiError(
                    f"GET {url}: continuationToken with no continuationUri"
                )
            return parsed.continuation_uri, parsed.value

        return list(ItemPaged[M](get_next, extract))

    def send_and_wait(self, method: str, path: str, body: JsonValue = None) -> None:
        """Send, and wait for the operation when Fabric answers 202."""
        response = self.send(method, path, body)
        if response.status_code == 202:
            self._wait(response)

    def send_for_result(
        self, method: str, path: str, body: JsonValue = None
    ) -> HttpResponse:
        """Send, and return the body or, after a 202, the operation's result."""
        response = self.send(method, path, body)
        if response.status_code != 202:
            return response
        return self._send("GET", f"{self._wait(response)}/result")

    def _send(self, method: str, url: str, body: JsonValue = None) -> HttpResponse:
        request = HttpRequest(method, url, json=body)
        try:
            response = self._client.send_request(request)
        except AzureError as error:
            raise FabricApiError(f"{method} {url} failed: {error}") from error
        status = response.status_code
        if status < 400:
            return response
        try:
            detail: ErrorDetail | None = ErrorDetail.model_validate_json(
                response.content
            )
        except ValidationError:
            detail = None  # Not a Fabric error body; the status still says enough.
        kind = {404: FabricNotFoundError, 409: FabricConflictError}.get(
            status, FabricApiError
        )
        said = f": {detail.error_code}: {detail.message}" if detail else ""
        raise kind(
            f"{method} {url} returned {status}{said}",
            status=status,
            error_code=detail.error_code if detail else None,
        )

    def _wait(self, accepted: HttpResponse) -> str:
        """Poll a 202 to ``Succeeded`` and return its operation URL."""
        location = accepted.headers.get("Location")
        if not location:
            raise FabricApiError(
                f"{accepted.request.url} returned 202 with no Location"
            )
        deadline = self._pacing.clock() + self._pacing.poll_timeout_s
        response = accepted
        while True:
            after = response.headers.get("Retry-After")
            self._pacing.sleep(
                self._retry.parse_retry_after(after)
                if after
                else self._pacing.default_poll_s
            )
            response = self._send("GET", location)
            operation = parse(Operation, response)
            if operation.status == "Succeeded":
                return location
            if operation.status == "Failed":
                error = operation.error
                said = f"{error.error_code}: {error.message}" if error else "no error"
                raise FabricApiError(
                    f"Fabric operation {location} failed: {said}",
                    error_code=error.error_code if error else None,
                )
            if self._pacing.clock() >= deadline:
                waited = self._pacing.poll_timeout_s
                raise FabricApiError(
                    f"Fabric operation {location} timed out after {waited}s"
                )
