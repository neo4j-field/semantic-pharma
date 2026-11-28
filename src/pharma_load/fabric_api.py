"""The transport for the Fabric REST API (``https://api.fabric.microsoft.com/v1``).

One azure-core pipeline sends every call: ``RetryPolicy`` first, then a
``BearerTokenCredentialPolicy`` for the Fabric scope. Both come from an
``AzureAuth``, so tests pass a fake credential and a replay transport. Every
URL must start with ``FABRIC_API/``, so a ``continuationUri`` on another host
raises before the token is sent there. A POST or PATCH is retried only on a
429, since a retried create can run twice.

List calls follow ``continuationUri`` through ``azure.core.paging.ItemPaged``.
A 202 is a long-running operation. The client polls the operation URL built
from its ``x-ms-operation-id``, never its ``Location``. It waits each
``Retry-After``, raises on ``Failed`` or after ``poll_timeout_s``, and reads
``/result`` only when asked. ``Retry-After`` counts only as whole
seconds, the one form Learn documents; any other value waits
``default_poll_s``. Retries and polls sleep through the injected ``sleep``,
so tests never wait.

Every failure raises ``FabricApiError``, a ``LoadError``. Bodies are parsed
into frozen Pydantic models, and one that does not fit raises. The item
operations live in ``fabric_items``. Dry runs are the callers' job.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Any, Literal, Protocol, Self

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
from pharma_load.azure_errors import azure_reason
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

    def reworded(self, message: str) -> Self:
        """A copy saying ``message``, with the same type, status, code and attributes.

        It skips the constructor, so a subclass whose constructor takes other
        arguments copies too. ``copy.copy`` would call ``type(self)(*self.args)``.
        The copy is shallow: mutable attributes are shared.
        """
        new = type(self).__new__(type(self))
        new.__dict__.update(self.__dict__)
        new.args = (message,)
        return new


class FabricNotFoundError(FabricApiError):
    """Fabric answered 404."""


class FabricConflictError(FabricApiError):
    """A conflict: the target already exists or clashes with another.

    The transport raises it for any 409. ``fabric_items`` also raises it for
    a create whose error code means "already exists", at any status, and
    from a Failed operation too, whose ``status`` is None.
    """


class FabricDuplicateNameError(FabricApiError):
    """Two or more items share the exact name, so the lookup cannot pick one.

    No request failed, so ``status`` is None. A rerun cannot fix it.
    """

    def __init__(self, what: str, name: str, count: int) -> None:
        super().__init__(f"{count} {what} named {name!r}")
        self.what = what
        self.name = name
        self.count = count


class FabricCaseOnlyNameError(FabricApiError):
    """No item has the exact name, but some differ from it only in case.

    ``case_matches`` holds those names, sorted. No request failed, so
    ``status`` is None. A rerun cannot fix it.
    """

    def __init__(self, what: str, name: str, case_matches: Iterable[str]) -> None:
        self.what = what
        self.name = name
        self.case_matches = tuple(sorted(case_matches))
        others = ", ".join(repr(n) for n in self.case_matches)
        verb = "differs" if len(self.case_matches) == 1 else "differ"
        super().__init__(
            f"no {what} named exactly {name!r}; {others} {verb} only in case"
        )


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
    """The item whose ``display_name`` is ``name``, None for none. Two raise.

    With no exact match, a name that differs only in case raises, so a
    mistyped name never reads as "missing" and leads to a second create.
    """
    listed = list(items)
    matches = [item for item in listed if item.display_name == name]
    if len(matches) > 1:
        raise FabricDuplicateNameError(what, name, len(matches))
    if matches:
        return matches[0]
    folded = name.casefold()
    case_matches = [
        i.display_name for i in listed if i.display_name.casefold() == folded
    ]
    if case_matches:
        raise FabricCaseOnlyNameError(what, name, case_matches)
    return None


def _retry_after_s(value: str | None, fallback: float) -> float:
    """``Retry-After`` as whole seconds, else ``fallback``, such as for an HTTP date."""
    text = (value or "").strip()
    return float(text) if text.isascii() and text.isdigit() else fallback


class _InjectedSleepRetry(RetryPolicy[HttpRequest, HttpResponse]):
    """azure-core's ``RetryPolicy``, sleeping through ``sleep`` not the transport.

    A POST or PATCH is retried only on a 429, with or without
    ``Retry-After``, while retries are left. Plain azure-core retries them on
    500, 503 and 504 too, and on any status with ``Retry-After``, so a create
    that succeeded before its error could run twice. Plain azure-core does
    not retry a 429 POST with no ``Retry-After``. A ``Retry-After`` sleep is
    capped at ``retry_backoff_max``. One that is not whole seconds, and a 429
    with none, sleeps ``fallback_s``, not the backoff, whose first step is 0
    and would retry a throttled call at once.
    """

    def __init__(
        self,
        sleep: Callable[[float], None],
        fallback_s: float,
        **kwargs: Any,  # noqa: ANN401
    ) -> None:
        super().__init__(**kwargs)
        self._sleep = sleep
        self._fallback_s = fallback_s

    def is_retry(
        self, settings: dict[str, Any], response: PipelineResponse[Any, Any]
    ) -> bool:
        if response.http_request.method.upper() in {"POST", "PATCH"}:
            throttled = response.http_response.status_code == 429
            return throttled and bool(settings["total"])
        return bool(super().is_retry(settings, response))

    def sleep(
        self,
        settings: dict[str, Any],
        transport: HttpTransport[Any, Any],
        response: PipelineResponse[Any, Any] | None = None,
    ) -> None:
        after = response.http_response.headers.get("Retry-After") if response else None
        throttled = response is not None and response.http_response.status_code == 429
        if after or throttled:
            delay = min(
                _retry_after_s(after, self._fallback_s), settings["max_backoff"]
            )
        else:
            delay = self.get_backoff_time(settings)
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
        retry = _InjectedSleepRetry(
            self._pacing.sleep,
            self._pacing.default_poll_s,
            retry_total=self._pacing.retry_total,
        )
        policies = [retry, BearerTokenCredentialPolicy(auth.credential, FABRIC_SCOPE)]
        # When auth.transport is None, PipelineClient builds its own transport,
        # which is never closed, the same as onelake.py.
        self._client = PipelineClient[HttpRequest, HttpResponse](
            FABRIC_API, policies=policies, transport=auth.transport
        )

    def send(self, method: str, path: str, body: JsonValue = None) -> HttpResponse:
        """Send one request. A status of 400 or more raises."""
        return self._send(method, f"{FABRIC_API}{path}", body)

    def list_all[M: BaseModel](self, page: type[Page[M]], path: str) -> list[M]:
        """Every ``value`` item of a list call, across all pages."""
        url = f"{FABRIC_API}{path}"
        fetched = {url}

        def get_next(next_url: str | None) -> HttpResponse:
            return self._send("GET", next_url or url)

        def extract(response: HttpResponse) -> tuple[str | None, list[M]]:
            parsed = parse(page, response)
            if parsed.continuation_token and not parsed.continuation_uri:
                raise FabricApiError(
                    f"GET {url}: continuationToken with no continuationUri"
                )
            # ItemPaged stops only on None, so an empty URI would refetch page 1.
            next_url = parsed.continuation_uri or None
            if next_url in fetched:
                raise FabricApiError(f"GET {url}: {next_url} was already fetched")
            if next_url:
                fetched.add(next_url)
            return next_url, parsed.value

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
        if not url.startswith(f"{FABRIC_API}/"):
            raise FabricApiError(f"{method} {url} is not under {FABRIC_API}/")
        request = HttpRequest(method, url, json=body)
        try:
            response = self._client.send_request(request)
        except AzureError as error:
            raise FabricApiError(
                f"{method} {url} failed: {azure_reason(error)}"
            ) from error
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
        if not (operation_id := accepted.headers.get("x-ms-operation-id")):
            raise FabricApiError(
                f"{accepted.request.url} returned 202 with no x-ms-operation-id"
            )
        location = f"{FABRIC_API}/operations/{operation_id}"
        deadline = self._pacing.clock() + self._pacing.poll_timeout_s
        response = accepted
        while True:
            after = response.headers.get("Retry-After")
            delay = _retry_after_s(after, self._pacing.default_poll_s)
            self._pacing.sleep(max(0.0, min(delay, deadline - self._pacing.clock())))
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
