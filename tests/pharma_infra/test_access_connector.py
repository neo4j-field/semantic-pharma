"""The Azure Databricks access connector over recorded ARM responses.

Rules:

- ``read`` GETs the connector at api-version 2026-01-01 and returns its
  resource id, identity principal id and location. A 404 with the code
  ``ResourceNotFound`` or ``ResourceGroupNotFound`` is missing (None). Any
  other 404 code, such as ``SubscriptionNotFound``, and any other failure,
  such as a 403 or a 500, raise ``InfraError`` with the reason. A connector
  with no identity principal id raises.
- ``create`` PUTs the location, a SystemAssigned identity and the tag
  ``project=semantic-pharma``, follows the operation to its end and returns
  the connector the final GET reads. A failed operation raises.
- ``delete`` DELETEs and follows the operation to its end. A failed
  operation raises with its reason.
- A transport passed in through ``AzureAuth`` is never closed.
- A dry run builds no client, sends nothing and logs each REST label.
"""

from __future__ import annotations

import json
import time
from urllib.parse import urlsplit

import pytest
from azure.core.exceptions import HttpResponseError
from pydantic import JsonValue

from pharma_infra.core.context import Context, InfraError
from pharma_infra.databricks.access_connector import (
    PLACEHOLDER,
    Connector,
    ConnectorTarget,
    create,
    delete,
    read,
)
from pharma_load.azure_auth import AzureAuth

from ..azure_replay import Fixture, NoSleepReplay, StaticCredential, load_fixture
from .conftest import ContextFactory

SUB = "00000000-0000-0000-0000-000000000001"
PATH = (
    f"/subscriptions/{SUB}/resourceGroups/rg"
    "/providers/Microsoft.Databricks/accessConnectors/pharma-onelake-connector"
)
API = "api-version=2026-01-01"
OPERATION = f"{PATH}/operationStatus/00000000-0000-0000-0000-0000000000d1"
TARGET = ConnectorTarget(SUB, "rg", "pharma-onelake-connector")
SP = "66666666-6666-4666-8666-666666666666"
CONNECTOR = Connector(PATH, SP, "West US")
# azure-core retries a 500 three times (RetryPolicy retry_status).
STATUS_RETRIES = 3


def arm(
    name: str,
    *,
    status: int | None = None,
    body: object = "keep",
    headers: dict[str, str] | None = None,
) -> Fixture:
    """An ARM fixture file with its response status, body or headers changed."""
    data = load_fixture("arm", name).model_dump(mode="json")
    if status is not None:
        data["response"]["status"] = status
    if body != "keep":
        data["response"]["body"] = body
    if headers is not None:
        data["response"]["headers"] |= headers
    return Fixture.model_validate(data)


def recorded_body(name: str) -> dict[str, JsonValue]:
    body = load_fixture("arm", name).response.body
    assert isinstance(body, dict)
    return body


def error(name: str, status: int, code: str) -> Fixture:
    return arm(name, status=status, body={"error": {"code": code, "message": "no"}})


class ClosingReplay(NoSleepReplay):
    """Replay that counts ``close()`` calls."""

    closed = 0

    def close(self) -> None:
        self.closed += 1
        super().close()


class SlowReplay(ClosingReplay):
    """Replay that holds each request for 0.2 s before it is received.

    azure-core's LROPoller sends its first status poll from a background
    thread at once, so the poll reaches a plain replay even when the caller
    never waits for ``.result()``. Held this long, the poll is received only
    by a caller that waits.
    """

    def send(self, request: object, **kwargs: object) -> object:
        time.sleep(0.2)
        return super().send(request, **kwargs)


def over(
    make_ctx: ContextFactory,
    *fixtures: Fixture | str,
    replay: type[ClosingReplay] = ClosingReplay,
) -> tuple[Context, ClosingReplay]:
    loaded = [arm(f) if isinstance(f, str) else f for f in fixtures]
    transport = replay(loaded)
    return make_ctx({}, azure=AzureAuth(StaticCredential(), transport)), transport


def sent(transport: NoSleepReplay) -> list[tuple[str, str, str]]:
    parts = [(r.method, urlsplit(r.url)) for r in transport.received]
    return [(method, url.path, url.query) for method, url in parts]


# read


def test_read_returns_the_connector(make_ctx: ContextFactory) -> None:
    ctx, transport = over(make_ctx, "access_connector_get")
    assert read(ctx, TARGET, None) == CONNECTOR
    assert sent(transport) == [("GET", PATH, API)]


@pytest.mark.parametrize("code", ["ResourceNotFound", "ResourceGroupNotFound"])
def test_read_says_missing_on_a_404_for_the_connector_or_group(
    make_ctx: ContextFactory, code: str
) -> None:
    ctx, transport = over(make_ctx, error("access_connector_get_404", 404, code))
    assert read(ctx, TARGET, PLACEHOLDER) is None
    transport.assert_all_used()


def test_read_raises_on_a_404_for_the_subscription(make_ctx: ContextFactory) -> None:
    # A wrong tenant or subscription must not read as "no connector".
    failed = error("access_connector_get_404", 404, "SubscriptionNotFound")
    ctx, transport = over(make_ctx, failed)
    with pytest.raises(InfraError) as err:
        read(ctx, TARGET, None)
    assert str(err.value) == (
        "Cannot read access connector pharma-onelake-connector: "
        "404 SubscriptionNotFound: no"
    )
    transport.assert_all_used()


def test_read_raises_on_a_404_with_no_error_code(make_ctx: ContextFactory) -> None:
    ctx, transport = over(make_ctx, arm("access_connector_get_404", body=None))
    with pytest.raises(InfraError) as err:
        read(ctx, TARGET, None)
    assert str(err.value) == (
        "Cannot read access connector pharma-onelake-connector: "
        "Operation returned an invalid status 'Not Found'"
    )
    transport.assert_all_used()


@pytest.mark.parametrize(
    ("status", "code", "attempts"),
    [(403, "AuthorizationFailed", 1), (500, "InternalServerError", 1 + STATUS_RETRIES)],
)
def test_read_raises_on_any_other_failure(
    make_ctx: ContextFactory, status: int, code: str, attempts: int
) -> None:
    failed = error("access_connector_get_404", status, code)
    ctx, transport = over(make_ctx, *[failed] * attempts)
    with pytest.raises(
        InfraError,
        match=f"Cannot read access connector pharma-onelake-connector: .*{code}",
    ) as err:
        read(ctx, TARGET, None)
    assert isinstance(err.value.__cause__, HttpResponseError)
    transport.assert_all_used()


def test_read_raises_on_a_connector_with_no_identity(
    make_ctx: ContextFactory,
) -> None:
    recorded = recorded_body("access_connector_get")
    body = {k: v for k, v in recorded.items() if k != "identity"}
    ctx, _ = over(make_ctx, arm("access_connector_get", body=body))
    with pytest.raises(InfraError, match="no identity principal id"):
        read(ctx, TARGET, None)


# create and delete


def test_create_puts_the_identity_location_and_tag(make_ctx: ContextFactory) -> None:
    ctx, transport = over(make_ctx, "access_connector_create_lro")
    assert create(ctx, TARGET, "westus") == CONNECTOR
    assert sent(transport) == [("PUT", PATH, API)]
    raw = transport.received[0].body
    assert raw is not None
    assert json.loads(raw) == {
        "location": "westus",
        "identity": {"type": "SystemAssigned"},
        "tags": {"project": "semantic-pharma"},
    }
    transport.assert_all_used()


def creating() -> Fixture:
    """The PUT's 201 while ARM still provisions: no principal id yet."""
    recorded = recorded_body("access_connector_create_lro")
    body = {
        **recorded,
        "identity": {"type": "SystemAssigned"},
        "properties": {"provisioningState": "Creating"},
    }
    poll = f"https://management.azure.com{OPERATION}?{API}"
    return arm(
        "access_connector_create_lro", body=body, headers={"Azure-AsyncOperation": poll}
    )


def test_create_returns_after_the_final_get(make_ctx: ContextFactory) -> None:
    # SlowReplay holds each poll, so only a create that waits reads the GET.
    ctx, transport = over(
        make_ctx,
        creating(),
        "access_connector_delete_lro_status",
        "access_connector_get",
        replay=SlowReplay,
    )
    assert create(ctx, TARGET, "westus") == CONNECTOR
    assert sent(transport) == [
        ("PUT", PATH, API),
        ("GET", OPERATION, API),
        ("GET", PATH, API),
    ]
    transport.assert_all_used()


def test_create_raises_when_the_operation_fails(make_ctx: ContextFactory) -> None:
    failed = {
        **recorded_body("access_connector_delete_lro_status"),
        "status": "Failed",
        "error": {"code": "Conflict", "message": "in use"},
    }
    ctx, _ = over(
        make_ctx, creating(), arm("access_connector_delete_lro_status", body=failed)
    )
    with pytest.raises(
        InfraError,
        match="Cannot create access connector pharma-onelake-connector: Conflict",
    ):
        create(ctx, TARGET, "westus")


def test_create_raises_with_the_reason(make_ctx: ContextFactory) -> None:
    ctx, _ = over(
        make_ctx, error("access_connector_create_lro", 400, "InvalidLocation")
    )
    with pytest.raises(
        InfraError,
        match=r"Cannot create access connector pharma-onelake-connector: .*InvalidLoc",
    ):
        create(ctx, TARGET, "westus")


def test_delete_follows_the_operation_to_its_end(make_ctx: ContextFactory) -> None:
    # SlowReplay holds the poll, so it is sent by now only if delete waited.
    ctx, transport = over(
        make_ctx,
        "access_connector_delete_lro",
        "access_connector_delete_lro_status",
        replay=SlowReplay,
    )
    delete(ctx, TARGET)
    assert sent(transport) == [("DELETE", PATH, API), ("GET", OPERATION, API)]
    transport.assert_all_used()


def test_delete_raises_when_the_operation_fails(make_ctx: ContextFactory) -> None:
    failed = {
        **recorded_body("access_connector_delete_lro_status"),
        "status": "Failed",
        "error": {"code": "Conflict", "message": "in use"},
    }
    ctx, _ = over(
        make_ctx,
        "access_connector_delete_lro",
        arm("access_connector_delete_lro_status", body=failed),
    )
    with pytest.raises(
        InfraError,
        match="Cannot delete access connector pharma-onelake-connector: Conflict",
    ):
        delete(ctx, TARGET)


def test_an_injected_transport_is_not_closed(make_ctx: ContextFactory) -> None:
    ctx, transport = over(
        make_ctx, "access_connector_get", "access_connector_create_lro"
    )
    read(ctx, TARGET, None)
    create(ctx, TARGET, "westus")
    transport.assert_all_used()
    assert transport.closed == 0


def test_dry_run_sends_nothing_and_logs_each_label(
    make_ctx: ContextFactory, capsys: pytest.CaptureFixture[str]
) -> None:
    ctx = make_ctx({}, dry_run=True)

    def no_client(env: object) -> AzureAuth:
        raise AssertionError("a dry run built a client")

    ctx.make_azure = no_client
    assert read(ctx, TARGET, PLACEHOLDER) is PLACEHOLDER
    assert create(ctx, TARGET, "westus") is None
    delete(ctx, TARGET)
    labels = [
        line.removeprefix("+ ")
        for line in capsys.readouterr().err.splitlines()
        if line.startswith("+ ")
    ]
    assert labels == [f"GET {PATH}", f"PUT {PATH}", f"DELETE {PATH}"]
