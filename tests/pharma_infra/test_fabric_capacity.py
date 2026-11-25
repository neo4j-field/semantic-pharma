"""``pharma-infra fabric capacity`` commands with a fake shell."""

from __future__ import annotations

from pathlib import Path

import pytest

from pharma_infra import cli
from pharma_infra.core.context import Completed, InfraError
from pharma_infra.fabric import capacity

CAPACITY_ENV = {
    "AZURE_SUBSCRIPTION_ID": "sub",
    "AZURE_RESOURCE_GROUP": "rg",
    "AZURE_LOCATION": "eastus2",
    "FABRIC_CAPACITY_NAME": "pharmacap",
    "FABRIC_CAPACITY_ADMINS": "a@x.com, b@x.com",
}
TARGET = [
    "--resource-group",
    "rg",
    "--capacity-name",
    "pharmacap",
    "--subscription",
    "sub",
]


# capacity


def test_capacity_create(make_ctx, shell) -> None:  # type: ignore[no-untyped-def]
    shell.responses[("az", "fabric", "capacity", "show")] = Completed(3)
    assert capacity.run(make_ctx(CAPACITY_ENV), "create") == 0
    assert shell.calls[-1] == [
        "az",
        "fabric",
        "capacity",
        "create",
        *TARGET,
        "--location",
        "eastus2",
        "--sku",
        "{name:F2,tier:Fabric}",
        "--administration",
        "{members:[a@x.com,b@x.com]}",
        "--tags",
        "project=semantic-pharma",
    ]


def test_capacity_create_skips_existing(make_ctx, shell) -> None:  # type: ignore[no-untyped-def]
    assert capacity.run(make_ctx(CAPACITY_ENV), "create") == 0
    assert not shell.ran("az", "fabric", "capacity", "create")


def test_capacity_create_needs_admins(make_ctx) -> None:  # type: ignore[no-untyped-def]
    env = {k: v for k, v in CAPACITY_ENV.items() if k != "FABRIC_CAPACITY_ADMINS"}
    with pytest.raises(InfraError, match="FABRIC_CAPACITY_ADMINS"):
        capacity.run(make_ctx(env), "create")


def test_capacity_resume_asks(make_ctx, shell, asker) -> None:  # type: ignore[no-untyped-def]
    capacity.run(make_ctx(CAPACITY_ENV, assume_yes=False), "resume")
    assert asker.prompts == [
        "Resume Fabric capacity pharmacap? Billing restarts. Type yes to continue: "
    ]
    assert shell.calls == [["az", "fabric", "capacity", "resume", *TARGET]]


def test_capacity_suspend_does_not_ask(make_ctx, shell, asker) -> None:  # type: ignore[no-untyped-def]
    capacity.run(make_ctx(CAPACITY_ENV, assume_yes=False), "suspend")
    assert asker.prompts == []
    assert shell.calls == [["az", "fabric", "capacity", "suspend", *TARGET]]


def test_capacity_show_reads_the_top_level_state(make_ctx, shell) -> None:  # type: ignore[no-untyped-def]
    assert capacity.run(make_ctx(CAPACITY_ENV), "show") == 0
    query = shell.calls[-1][shell.calls[-1].index("--query") + 1]
    assert "state:state" in query
    assert "properties" not in query


def test_capacity_delete_missing(make_ctx, shell) -> None:  # type: ignore[no-untyped-def]
    shell.responses[("az", "fabric", "capacity", "show")] = Completed(3)
    assert capacity.run(make_ctx(CAPACITY_ENV), "delete") == 0
    assert not shell.ran("az", "fabric", "capacity", "delete")


def test_capacity_delete(make_ctx, shell) -> None:  # type: ignore[no-untyped-def]
    assert capacity.run(make_ctx(CAPACITY_ENV), "delete") == 0
    assert shell.calls[-1] == ["az", "fabric", "capacity", "delete", *TARGET, "--yes"]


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


def test_cli_reports_missing_settings(make_ctx, capsys) -> None:  # type: ignore[no-untyped-def]
    code = cli.main(["fabric", "capacity", "show"], lambda **_: make_ctx())
    assert code == 2
    err = capsys.readouterr().err
    assert "ERROR: Set these variables in " in err
    assert ".env (see .env.sample): AZURE_SUBSCRIPTION_ID" in err


def test_cli_exits_1_when_a_command_fails(make_ctx, shell, capsys) -> None:  # type: ignore[no-untyped-def]
    shell.responses[("az", "fabric", "capacity", "suspend")] = Completed(1)
    code = cli.main(
        ["fabric", "capacity", "suspend"], lambda **_: make_ctx(CAPACITY_ENV)
    )
    assert code == 1
    assert "ERROR: az failed with exit code 1" in capsys.readouterr().err
