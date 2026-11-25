"""``pharma-infra fabric capacity`` over the ARM replay transport.

Rules:

- ``create`` sends one PUT with the location, sku F2 in the Fabric tier, the
  admins split on commas with spaces stripped, and tag project=semantic-pharma.
  It skips a capacity that exists.
- ``suspend`` and ``resume`` POST and wait for the operation. ``resume`` asks
  first and ``suspend`` does not.
- ``show`` prints name, state, sku and location as JSON.
- ``delete`` of a missing capacity sends no DELETE.
- ``state()`` returns ``properties.state``, ``None`` only on a 404, and raises
  ``InfraError`` on any other failed read, such as a 403 or a 500.
- A failed write raises ``InfraError``.
- A dry run of every action sends no request and prints each REST label.
"""

from __future__ import annotations

import json
from pathlib import Path
from urllib.parse import urlsplit

import pytest
from azure.core.exceptions import HttpResponseError

from pharma_infra import cli
from pharma_infra.core.context import Context, InfraError
from pharma_infra.fabric import capacity
from pharma_load.azure_auth import AzureAuth

from ..azure_replay import (
    Fixture,
    RecordedRequest,
    ReplayTransport,
    StaticCredential,
    load_fixture,
)
from .conftest import Asker, ContextFactory

SUB = "00000000-0000-0000-0000-000000000001"
CAPACITY_ENV = {
    "AZURE_SUBSCRIPTION_ID": SUB,
    "AZURE_RESOURCE_GROUP": "TestRG",
    "AZURE_LOCATION": "westcentralus",
    "FABRIC_CAPACITY_NAME": "pharmacap",
    "FABRIC_CAPACITY_ADMINS": "admin1@example.com, admin2@example.com",
}
PATH = (
    f"/subscriptions/{SUB}/resourceGroups/TestRG"
    "/providers/Microsoft.Fabric/capacities/pharmacap"
)
OPERATIONS = f"/subscriptions/{SUB}/providers/Microsoft.Fabric/locations/westcentralus"
# azure-core retries a 500 three times (RetryPolicy retry_status).
STATUS_RETRIES = 3


class NoSleepReplay(ReplayTransport):
    """Replay without the real waits between retries."""

    def sleep(self, duration: float) -> None:
        """Do not wait."""


def replay(*names: str) -> NoSleepReplay:
    return NoSleepReplay([load_fixture("arm", name) for name in names])


def over(
    make_ctx: ContextFactory, transport: ReplayTransport, *, assume_yes: bool = True
) -> Context:
    auth = AzureAuth(StaticCredential(), transport)
    return make_ctx(CAPACITY_ENV, azure=auth, assume_yes=assume_yes)


def sent(transport: ReplayTransport) -> list[tuple[str, str]]:
    return [(r.method, urlsplit(r.url).path) for r in transport.received]


def as_post(name: str, path: str) -> Fixture:
    """A recorded error response, served for a POST to ``path``."""
    recorded = load_fixture("arm", name)
    url = f"https://management.azure.com{path}?api-version=2023-11-01"
    return recorded.model_copy(
        update={"request": RecordedRequest(method="POST", url=url)}
    )


# create


def test_capacity_create_sends_location_sku_admins_and_tag(
    make_ctx: ContextFactory,
) -> None:
    transport = replay(
        "capacity_get_404",
        "capacity_create_lro",
        "capacity_create_lro_status",
        "capacity_get",
    )
    assert capacity.run(over(make_ctx, transport), "create") == 0
    transport.assert_all_used()
    assert sent(transport) == [
        ("GET", PATH),
        ("PUT", PATH),
        ("GET", f"{OPERATIONS}/operationstatuses/00000000-0000-0000-0000-0000000000c1"),
        ("GET", PATH),
    ]
    body = transport.received[1].body
    assert body is not None
    assert json.loads(body) == {
        "location": "westcentralus",
        "sku": {"name": "F2", "tier": "Fabric"},
        "properties": {
            "administration": {"members": ["admin1@example.com", "admin2@example.com"]}
        },
        "tags": {"project": "semantic-pharma"},
    }


def test_capacity_create_skips_existing(make_ctx: ContextFactory) -> None:
    transport = replay("capacity_get")
    assert capacity.run(over(make_ctx, transport), "create") == 0
    assert sent(transport) == [("GET", PATH)]


def test_capacity_create_stops_when_the_read_fails(make_ctx: ContextFactory) -> None:
    transport = replay("capacity_get_403")
    with pytest.raises(InfraError, match="Cannot read Fabric capacity pharmacap"):
        capacity.run(over(make_ctx, transport), "create")
    assert sent(transport) == [("GET", PATH)]


def test_capacity_create_needs_admins(make_ctx: ContextFactory) -> None:
    env = {k: v for k, v in CAPACITY_ENV.items() if k != "FABRIC_CAPACITY_ADMINS"}
    with pytest.raises(InfraError, match="FABRIC_CAPACITY_ADMINS"):
        capacity.run(make_ctx(env), "create")


# suspend and resume


def test_capacity_resume_asks(make_ctx: ContextFactory, asker: Asker) -> None:
    transport = replay(
        "capacity_resume_lro",
        "capacity_resume_lro_status",
        "capacity_resume_lro_result",
    )
    assert capacity.run(over(make_ctx, transport, assume_yes=False), "resume") == 0
    assert asker.prompts == [
        "Resume Fabric capacity pharmacap? Billing restarts. Type yes to continue: "
    ]
    transport.assert_all_used()
    assert sent(transport)[0] == ("POST", f"{PATH}/resume")


def test_capacity_suspend_does_not_ask(make_ctx: ContextFactory, asker: Asker) -> None:
    transport = replay(
        "capacity_suspend_lro",
        "capacity_suspend_lro_status",
        "capacity_suspend_lro_result",
    )
    assert capacity.run(over(make_ctx, transport, assume_yes=False), "suspend") == 0
    assert asker.prompts == []
    transport.assert_all_used()
    assert sent(transport) == [
        ("POST", f"{PATH}/suspend"),
        ("GET", f"{OPERATIONS}/operationstatuses/00000000-0000-0000-0000-0000000000c2"),
        ("GET", f"{OPERATIONS}/operationresults/00000000-0000-0000-0000-0000000000c2"),
    ]


def test_capacity_suspend_failure_raises(make_ctx: ContextFactory) -> None:
    transport = NoSleepReplay([as_post("capacity_get_403", f"{PATH}/suspend")])
    with pytest.raises(InfraError, match="Cannot suspend Fabric capacity pharmacap"):
        capacity.run(over(make_ctx, transport), "suspend")


# show


def test_capacity_show_prints_name_state_sku_location(
    make_ctx: ContextFactory, capsys: pytest.CaptureFixture[str]
) -> None:
    assert capacity.run(over(make_ctx, replay("capacity_get")), "show") == 0
    assert json.loads(capsys.readouterr().out) == {
        "name": "pharmacap",
        "state": "Active",
        "sku": "F2",
        "location": "West Central US",
    }


def test_capacity_show_missing_raises(make_ctx: ContextFactory) -> None:
    with pytest.raises(InfraError, match="Fabric capacity pharmacap does not exist"):
        capacity.run(over(make_ctx, replay("capacity_get_404")), "show")


# delete


def test_capacity_delete_missing(make_ctx: ContextFactory) -> None:
    transport = replay("capacity_get_404")
    assert capacity.run(over(make_ctx, transport), "delete") == 0
    assert sent(transport) == [("GET", PATH)]


def test_capacity_delete(make_ctx: ContextFactory) -> None:
    transport = replay(
        "capacity_get", "capacity_delete_lro", "capacity_delete_lro_status"
    )
    assert capacity.run(over(make_ctx, transport), "delete") == 0
    transport.assert_all_used()
    assert ("DELETE", PATH) in sent(transport)


# state


@pytest.mark.parametrize(
    ("name", "expected"),
    [("capacity_get", "Active"), ("capacity_get_paused", "Paused")],
)
def test_state_returns_the_capacity_state(
    make_ctx: ContextFactory, name: str, expected: str
) -> None:
    assert capacity.state(over(make_ctx, replay(name))) == expected


def test_state_is_none_only_when_missing(make_ctx: ContextFactory) -> None:
    assert capacity.state(over(make_ctx, replay("capacity_get_404"))) is None


@pytest.mark.parametrize(
    ("name", "attempts"),
    [("capacity_get_403", 1), ("capacity_get_500", 1 + STATUS_RETRIES)],
)
def test_state_raises_on_a_failed_read(
    make_ctx: ContextFactory, name: str, attempts: int
) -> None:
    transport = replay(*[name] * attempts)
    with pytest.raises(
        InfraError, match="Cannot read Fabric capacity pharmacap"
    ) as err:
        capacity.state(over(make_ctx, transport))
    assert isinstance(err.value.__cause__, HttpResponseError)
    transport.assert_all_used()


# dry run: the default make_ctx transport fails on any request


@pytest.mark.parametrize(
    ("action", "labels"),
    [
        ("create", [f"GET {PATH}", f"PUT {PATH}"]),
        ("suspend", [f"POST {PATH}/suspend"]),
        ("resume", [f"POST {PATH}/resume"]),
        ("show", [f"GET {PATH}"]),
        ("delete", [f"GET {PATH}", f"DELETE {PATH}"]),
    ],
)
def test_dry_run_sends_no_request(
    make_ctx: ContextFactory,
    capsys: pytest.CaptureFixture[str],
    action: str,
    labels: list[str],
) -> None:
    ctx = make_ctx(CAPACITY_ENV, dry_run=True)
    assert capacity.run(ctx, action) == 0
    printed = [line.removeprefix("+ ") for line in capsys.readouterr().err.splitlines()]
    assert [line for line in printed if line in labels] == labels


def test_state_dry_run_sends_no_request(make_ctx: ContextFactory) -> None:
    assert capacity.state(make_ctx(CAPACITY_ENV, dry_run=True)) is None


# CLI


def test_cli_parses_flags_after_the_command() -> None:
    args = cli.build_parser().parse_args(
        ["fabric", "capacity", "resume", "--yes", "--dry-run"]
    )
    assert (args.command, args.action, args.yes, args.dry_run) == (
        "capacity",
        "resume",
        True,
        True,
    )
    assert cli.build_parser().parse_args(["fabric", "smoke-load"]).method == "api"
    load = cli.build_parser().parse_args(["fabric", "load"])
    assert (load.manifest, load.method, load.no_verify) == (
        Path("data/manifest.json"),
        "api",
        False,
    )
    with pytest.raises(SystemExit):
        cli.build_parser().parse_args(["fabric", "capacity", "pause"])


def test_cli_reports_missing_settings(
    make_ctx: ContextFactory, capsys: pytest.CaptureFixture[str]
) -> None:
    code = cli.main(["fabric", "capacity", "show"], lambda **_: make_ctx())
    assert code == 2
    err = capsys.readouterr().err
    assert "ERROR: Set these variables in " in err
    assert ".env (see .env.sample): AZURE_SUBSCRIPTION_ID" in err


def test_cli_exits_1_when_a_command_fails(
    make_ctx: ContextFactory, capsys: pytest.CaptureFixture[str]
) -> None:
    transport = NoSleepReplay([as_post("capacity_get_403", f"{PATH}/suspend")])
    code = cli.main(
        ["fabric", "capacity", "suspend"], lambda **_: over(make_ctx, transport)
    )
    assert code == 1
    assert "ERROR: Cannot suspend Fabric capacity pharmacap" in capsys.readouterr().err
