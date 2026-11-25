"""``pharma-infra databricks smoke-federation`` with fake SQL engines."""

from __future__ import annotations

from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from pharma_infra import cli
from pharma_infra.core.context import InfraError
from pharma_infra.databricks import smoke as databricks
from pharma_infra.fabric import smoke as fabric
from pharma_load.engines import EngineError

DBX_ENV = {"DATABRICKS_WAREHOUSE_ID": "wh-1"}


@pytest.fixture
def data_dbo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """An empty stand-in for data/fabric/dbo, so tests never read the real data."""
    folder = tmp_path / "data" / "fabric" / "dbo"
    folder.mkdir(parents=True)
    monkeypatch.setattr(fabric, "DATA_DBO", folder)
    return folder


@pytest.fixture
def dbx_engine(make_engine):  # type: ignore[no-untyped-def]
    """A FakeEngine for the warehouse with the given counts."""

    def build(count: object, dashed: object = None):  # type: ignore[no-untyped-def]
        return make_engine(
            [
                ("dbsql_version", [("2025.40",)]),
                ("SHOW TABLES", [("dbo", "material_ndc_xref", False)]),
                ("LIKE", [(count if dashed is None else dashed,)]),
                ("COUNT(*)", count if isinstance(count, Exception) else [(count,)]),
            ]
        )

    return build


def _no_lake(env: object) -> object:
    raise AssertionError("the Lakehouse endpoint must not be used")


def test_smoke_federation_pass_from_the_smoke_file(  # type: ignore[no-untyped-def]
    make_ctx, dbx_engine, data_dbo, capsys
) -> None:
    engine = dbx_engine(5)
    ctx = make_ctx(DBX_ENV)
    assert databricks.smoke_federation(ctx, engine.connect, _no_lake) == 0  # type: ignore[arg-type]
    out = capsys.readouterr().out
    assert "RESULT INFO: Warehouse DBSQL version: 2025.40" in out
    assert "supply_demo.dbo.material_ndc_xref returns 5 rows" in out
    assert "RESULT PASS: NDC dashes survive federation" in out
    assert "SELECT COUNT(*) FROM supply_demo.dbo.material_ndc_xref" in engine.queries
    assert len(list(ctx.log_dir.glob("databricks_smoke_federation_*.log"))) == 1


def test_smoke_federation_expects_the_parquet_row_count(  # type: ignore[no-untyped-def]
    make_ctx, dbx_engine, data_dbo, capsys
) -> None:
    pq.write_table(
        pa.table({"NDC": ["99101-0101-05"] * 85}),
        data_dbo / "MATERIAL_NDC_XREF.parquet",
    )
    ctx = make_ctx(DBX_ENV)
    assert databricks.smoke_federation(ctx, dbx_engine(5).connect, _no_lake) == 1  # type: ignore[arg-type]
    assert "count 5 does not match the Lakehouse count 85" in capsys.readouterr().out


def test_smoke_federation_counts_through_the_endpoint(  # type: ignore[no-untyped-def]
    make_ctx, make_engine, dbx_engine, data_dbo, capsys
) -> None:
    lake = make_engine([("COUNT(*)", [(40,)])])
    env = {
        **DBX_ENV,
        "FABRIC_SMOKE_TABLE": "BOM",
        "FABRIC_SQL_ENDPOINT": "abc.datawarehouse.fabric.microsoft.com",
    }
    engine = dbx_engine(40)
    assert databricks.smoke_federation(make_ctx(env), engine.connect, lake.connect) == 0
    assert lake.queries == ["SELECT COUNT(*) FROM dbo.BOM;"]
    assert not any("LIKE" in query for query in engine.queries)
    out = capsys.readouterr().out
    assert "supply_demo.dbo.bom returns 40 rows" in out
    assert "NDC dashes" not in out


def test_smoke_federation_reports_undashed_ndc(  # type: ignore[no-untyped-def]
    make_ctx, dbx_engine, data_dbo, capsys
) -> None:
    engine = dbx_engine(5, dashed=2)
    assert databricks.smoke_federation(make_ctx(DBX_ENV), engine.connect, _no_lake) == 1  # type: ignore[arg-type]
    assert "Only 2 of 5 NDC values are dashed" in capsys.readouterr().out


def test_smoke_federation_fails_when_the_table_is_missing(  # type: ignore[no-untyped-def]
    make_ctx, dbx_engine, data_dbo, capsys
) -> None:
    engine = dbx_engine(EngineError("TABLE_OR_VIEW_NOT_FOUND"))
    assert databricks.smoke_federation(make_ctx(DBX_ENV), engine.connect, _no_lake) == 1  # type: ignore[arg-type]
    captured = capsys.readouterr()
    assert "TABLE_OR_VIEW_NOT_FOUND" in captured.err
    assert "count error does not match" in captured.out


def test_smoke_federation_dry_run_connects_to_nothing(  # type: ignore[no-untyped-def]
    make_ctx, data_dbo, capsys
) -> None:
    ctx = make_ctx(DBX_ENV, dry_run=True)
    assert databricks.smoke_federation(ctx, _no_lake, _no_lake) == 0  # type: ignore[arg-type]
    err = capsys.readouterr().err
    assert "+ SHOW TABLES IN supply_demo.dbo" in err
    assert "[dry-run] Would compare the counts." in err


def test_smoke_federation_needs_the_warehouse(make_ctx) -> None:  # type: ignore[no-untyped-def]
    with pytest.raises(InfraError, match="DATABRICKS_WAREHOUSE_ID"):
        databricks.smoke_federation(make_ctx())


def test_cli_parses_smoke_federation() -> None:
    args = cli.build_parser().parse_args(["databricks", "smoke-federation", "-y"])
    assert (args.platform, args.command, args.yes) == (
        "databricks",
        "smoke-federation",
        True,
    )
    with pytest.raises(SystemExit):
        cli.build_parser().parse_args(["databricks", "capacity", "show"])
