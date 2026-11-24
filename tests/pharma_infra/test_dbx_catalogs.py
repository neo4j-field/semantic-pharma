"""``pharma-infra databricks catalogs`` with a fake Unity Catalog API."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from types import SimpleNamespace
from typing import Any

import pytest
from databricks.sdk.errors import NotFound
from databricks.sdk.service.catalog import CatalogInfo, VolumeType

from pharma_infra import cli
from pharma_infra.core.context import InfraError
from pharma_infra.databricks import catalogs
from pharma_settings import read_env_file

DEMO_SCHEMAS = ["biz", "core", "mart", "raw_3p", "ref", "sandbox", "staging"]
SEMANTIC_SCHEMAS = ["metrics", "ref", "tools", "memory"]


@dataclass
class FakeUC:
    """A metastore: the full names that exist, and every change made."""

    existing: set[str] = field(default_factory=set)
    calls: list[tuple[Any, ...]] = field(default_factory=list)

    def _get(self, name: str) -> Any:
        if name not in self.existing:
            raise NotFound(f"{name} does not exist")
        return CatalogInfo(name=name, comment="c")

    def client(self) -> Any:
        def create_catalog(name: str, **kwargs: Any) -> None:
            self.calls.append(("catalog", name, kwargs))

        return SimpleNamespace(
            catalogs=SimpleNamespace(
                get=self._get,
                create=create_catalog,
                delete=lambda name, force: self.calls.append(("drop", name, force)),
            ),
            schemas=SimpleNamespace(
                get=self._get,
                create=lambda name, catalog: self.calls.append(
                    ("schema", f"{catalog}.{name}")
                ),
            ),
            volumes=SimpleNamespace(
                read=self._get,
                create=lambda *args, **kwargs: self.calls.append(
                    ("volume", args, kwargs)
                ),
            ),
        )


@pytest.fixture
def uc() -> FakeUC:
    return FakeUC()


def test_create_makes_everything(make_ctx, uc, tmp_path) -> None:  # type: ignore[no-untyped-def]
    assert catalogs.run(make_ctx(workspace=uc.client()), "create") == 0
    comment = {"comment": "semantic-pharma demo data (C1)", "storage_root": None}
    assert uc.calls[0] == ("catalog", "pharma_demo", comment)
    assert [c[1] for c in uc.calls if c[0] == "schema"] == [
        *(f"pharma_demo.{s}" for s in DEMO_SCHEMAS),
        *(f"pharma_semantic.{s}" for s in SEMANTIC_SCHEMAS),
    ]
    assert uc.calls[8][:2] == ("catalog", "pharma_semantic")
    assert uc.calls[-1] == (
        "volume",
        ("pharma_demo", "staging", "parquet", VolumeType.MANAGED),
        {"comment": "Parquet staging for the Databricks loader"},
    )
    stored = read_env_file(tmp_path / ".env")
    assert (
        stored["PHARMA_STAGING_VOLUME_PATH"] == "/Volumes/pharma_demo/staging/parquet"
    )


def test_create_skips_what_exists(make_ctx, uc) -> None:  # type: ignore[no-untyped-def]
    uc.existing = {
        "pharma_demo",
        "pharma_semantic",
        "pharma_demo.staging.parquet",
        *(f"pharma_demo.{s}" for s in DEMO_SCHEMAS),
        *(f"pharma_semantic.{s}" for s in SEMANTIC_SCHEMAS),
    }
    catalogs.run(make_ctx(workspace=uc.client()), "create")
    assert uc.calls == []


def test_create_uses_the_storage_root(make_ctx, uc) -> None:  # type: ignore[no-untyped-def]
    env = {"DATABRICKS_CATALOG_STORAGE_ROOT": "abfss://uc@acct.dfs.core.windows.net/"}
    catalogs.run(make_ctx(env, workspace=uc.client()), "create")
    roots = [c[2]["storage_root"] for c in uc.calls if c[0] == "catalog"]
    assert roots == [
        "abfss://uc@acct.dfs.core.windows.net/pharma_demo",
        "abfss://uc@acct.dfs.core.windows.net/pharma_semantic",
    ]


def test_show_prints_both_catalogs(make_ctx, uc, capsys) -> None:  # type: ignore[no-untyped-def]
    uc.existing = {"pharma_demo", "pharma_semantic"}
    catalogs.run(make_ctx(workspace=uc.client()), "show")
    out = capsys.readouterr().out
    assert '"name": "pharma_demo"' in out
    assert '"name": "pharma_semantic"' in out


def test_delete_drops_semantic_then_demo(make_ctx, uc, asker) -> None:  # type: ignore[no-untyped-def]
    uc.existing = {"pharma_demo", "pharma_semantic"}
    catalogs.run(make_ctx(workspace=uc.client(), assume_yes=False), "delete")
    assert uc.calls == [
        ("drop", "pharma_semantic", True),
        ("drop", "pharma_demo", True),
    ]
    assert "every schema, table and volume" in asker.prompts[0]


def test_delete_skips_a_missing_catalog(make_ctx, uc, capsys) -> None:  # type: ignore[no-untyped-def]
    uc.existing = {"pharma_demo"}
    catalogs.run(make_ctx(workspace=uc.client()), "delete")
    assert uc.calls == [("drop", "pharma_demo", True)]
    assert "Catalog pharma_semantic does not exist." in capsys.readouterr().err


def test_delete_stops_when_the_user_says_no(make_ctx, uc, asker) -> None:  # type: ignore[no-untyped-def]
    asker.answer = "no"
    uc.existing = {"pharma_demo", "pharma_semantic"}
    with pytest.raises(InfraError, match="Stopped by user"):
        catalogs.run(make_ctx(workspace=uc.client(), assume_yes=False), "delete")
    assert uc.calls == []


@pytest.mark.parametrize("action", ["create", "show", "delete"])
def test_dry_run_calls_nothing(make_ctx, tmp_path, capsys, action) -> None:  # type: ignore[no-untyped-def]
    # No workspace client: any API call would fail on None.
    assert catalogs.run(make_ctx(dry_run=True), action) == 0
    assert not (tmp_path / ".env").exists()
    captured = capsys.readouterr()
    if action == "create":
        assert "+ create managed volume pharma_demo.staging.parquet" in captured.err
    if action == "delete":
        assert "+ delete catalog pharma_demo with everything in it" in captured.err
    if action == "show":
        assert json.loads(captured.out.split("}")[0] + "}") == {"name": "pharma_demo"}


def test_cli_rejects_extra_arguments() -> None:
    args = cli.build_parser().parse_args(["databricks", "catalogs", "show"])
    assert (args.command, args.action) == ("catalogs", "show")
    for argv in (["show", "extra"], ["stop"]):
        with pytest.raises(SystemExit):
            cli.build_parser().parse_args(["databricks", "catalogs", *argv])
