"""``pharma-infra fabric load`` with a fake pharma-load."""

from __future__ import annotations

from pathlib import Path

import pytest

from pharma_infra import cli
from pharma_infra.core.context import InfraConfigError
from pharma_infra.fabric import load as fabric_load

from .conftest import ContextFactory

FABRIC_ENV = {
    "FABRIC_WORKSPACE_NAME": "pharma-ws",
    "FABRIC_WORKSPACE_ID": "ws-id",
    "FABRIC_LAKEHOUSE_ID": "lh-id",
    "FABRIC_SQL_ENDPOINT": "abc.datawarehouse.fabric.microsoft.com",
}


# full load


def test_load_runs_pharma_load_then_verify(make_ctx) -> None:  # type: ignore[no-untyped-def]
    calls: list[list[str]] = []

    def fake_pharma_load(argv: list[str], clients: object) -> int:
        calls.append(argv)
        return 0

    manifest = Path("data/manifest.json")
    ctx = make_ctx(FABRIC_ENV)
    assert fabric_load.run(ctx, manifest, run_pharma_load=fake_pharma_load) == 0
    assert calls == [
        ["fabric", "--manifest", "data/manifest.json"],
        ["verify", "--manifest", "data/manifest.json", "--platform", "fabric"],
    ]


def test_load_stops_when_the_load_fails(make_ctx) -> None:  # type: ignore[no-untyped-def]
    calls: list[list[str]] = []

    def fake_pharma_load(argv: list[str], clients: object) -> int:
        calls.append(argv)
        return 2

    ctx = make_ctx(FABRIC_ENV)
    assert fabric_load.run(ctx, Path("m.json"), run_pharma_load=fake_pharma_load) == 2
    assert [call[0] for call in calls] == ["fabric"]


@pytest.mark.parametrize("missing", ["FABRIC_WORKSPACE_ID", "FABRIC_LAKEHOUSE_ID"])
def test_load_requires_the_fabric_ids(make_ctx, missing: str) -> None:  # type: ignore[no-untyped-def]
    def fail(*_: object) -> int:
        raise AssertionError("must stop before pharma-load")

    env = {name: value for name, value in FABRIC_ENV.items() if name != missing}
    with pytest.raises(InfraConfigError, match=missing):
        fabric_load.run(make_ctx(env), Path("m.json"), run_pharma_load=fail)


def test_load_dry_run_calls_nothing(make_ctx) -> None:  # type: ignore[no-untyped-def]
    def fail(*_: object) -> int:
        raise AssertionError("dry run must not load")

    ctx = make_ctx(dry_run=True)
    assert fabric_load.run(ctx, Path("m.json"), verify=False, run_pharma_load=fail) == 0


def test_load_rejects_the_method_flag() -> None:
    with pytest.raises(SystemExit) as raised:
        cli.build_parser().parse_args(["fabric", "load", "--method", "api"])
    assert raised.value.code == 2


def test_the_epilog_names_what_load_requires(
    make_ctx: ContextFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The names come from the require_env calls run() makes, not a copied list.
    ctx = make_ctx(FABRIC_ENV)
    required: list[str] = []
    real = ctx.require_env

    def record(*names: str) -> None:
        required.extend(names)
        real(*names)

    monkeypatch.setattr(ctx, "require_env", record)
    assert fabric_load.run(ctx, Path("m.json"), run_pharma_load=lambda *_: 0) == 0
    assert required
    assert [name for name in required if name not in fabric_load.EPILOG] == []
    for smoke_only in ("FABRIC_SMOKE_TABLE", "Files/smoke"):
        assert smoke_only not in fabric_load.EPILOG
