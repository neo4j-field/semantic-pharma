"""``pharma-infra databricks smoke-cte`` with a fake SDK statement client."""

from __future__ import annotations

from dataclasses import dataclass, field
from types import SimpleNamespace
from typing import Any

import pytest
from databricks.sdk.errors import NotFound
from databricks.sdk.service.sql import (
    Channel,
    ChannelName,
    GetWarehouseResponse,
    State,
    StatementState,
)

from pharma_infra import cli
from pharma_infra.core.context import InfraError
from pharma_infra.databricks import smoke

CTE_ENV = {"DATABRICKS_WAREHOUSE_ID": "wh-1"}
GOOD_ROWS = [
    ["FG-1001", "BULK-01", "1", "1.0"],
    ["FG-1001", "API-01", "2", "0.5"],
    ["FG-1001", "RM-221", "3", "1.0"],
]


def _response(rows: list[list[Any]] | None = None, error: str = "") -> Any:
    state = StatementState.FAILED if error else StatementState.SUCCEEDED
    return SimpleNamespace(
        statement_id="st-1",
        status=SimpleNamespace(state=state, error=SimpleNamespace(message=error)),
        result=SimpleNamespace(data_array=rows),
        manifest=SimpleNamespace(total_chunk_count=1),
    )


@dataclass
class FakeStatements:
    """Answers the version query and the CTE query."""

    version: Any = field(default_factory=lambda: _response([["2025.40"]]))
    cte: Any = field(default_factory=lambda: _response(GOOD_ROWS))
    statements: list[str] = field(default_factory=list)

    def execute_statement(self, **kwargs: Any) -> Any:
        statement = kwargs["statement"]
        self.statements.append(statement)
        return self.version if "current_version" in statement else self.cte


@dataclass
class FakeWarehouses:
    error: Exception | None = None

    def get(self, warehouse_id: str) -> GetWarehouseResponse:
        if self.error:
            raise self.error
        return GetWarehouseResponse(
            id=warehouse_id,
            name="pharma-wh",
            cluster_size="2X-Small",
            enable_serverless_compute=True,
            channel=Channel(name=ChannelName.CHANNEL_NAME_CURRENT),
            state=State.RUNNING,
        )


def _workspace(
    statements: FakeStatements | None = None, warehouses: FakeWarehouses | None = None
) -> Any:
    return SimpleNamespace(
        statement_execution=statements or FakeStatements(),
        warehouses=warehouses or FakeWarehouses(),
    )


def test_smoke_cte_passes(make_ctx, capsys) -> None:  # type: ignore[no-untyped-def]
    statements = FakeStatements()
    ctx = make_ctx(CTE_ENV, workspace=_workspace(statements))
    assert smoke.smoke_cte(ctx) == 0
    captured = capsys.readouterr()
    assert (
        '{"name":"pharma-wh","cluster_size":"2X-Small","warehouse_type":null,'
        '"enable_serverless_compute":true,"channel":{"name":"CHANNEL_NAME_CURRENT"},'
        '"state":"RUNNING"}'
    ) in captured.out
    assert "RESULT INFO: Warehouse DBSQL version: 2025.40" in captured.out
    assert "RESULT PASS: Recursive CTE with MAX RECURSION LEVEL" in captured.out
    assert 'Rows: [["FG-1001","BULK-01","1","1.0"]' in captured.err
    cte = statements.statements[1]
    assert cte.startswith("WITH RECURSIVE")
    assert "MAX RECURSION LEVEL 20" in cte
    assert not cte.endswith(";")
    assert len(list(ctx.log_dir.glob("databricks_smoke_recursive_cte_*.log"))) == 1


def test_smoke_cte_fails_on_the_wrong_path(make_ctx, capsys) -> None:  # type: ignore[no-untyped-def]
    rows = [*GOOD_ROWS[:1], ["FG-1001", "EXC-01", "2", "0.25"], *GOOD_ROWS[1:]]
    statements = FakeStatements(cte=_response(rows))
    assert smoke.smoke_cte(make_ctx(CTE_ENV, workspace=_workspace(statements))) == 1
    assert (
        "RESULT FAIL: Recursive CTE ran but returned BULK-01,EXC-01,API-01,RM-221, "
        "expected BULK-01,API-01,RM-221"
    ) in capsys.readouterr().out


def test_smoke_cte_records_the_limit(make_ctx, capsys) -> None:  # type: ignore[no-untyped-def]
    statements = FakeStatements(cte=_response(error="PARSE_SYNTAX_ERROR at RECURSIVE"))
    assert smoke.smoke_cte(make_ctx(CTE_ENV, workspace=_workspace(statements))) == 1
    captured = capsys.readouterr()
    assert "RESULT INFO: Warehouse DBSQL version: 2025.40" in captured.out
    assert (
        "RESULT FAIL: Recursive CTE is not supported on this warehouse. "
        "Limit recorded: SQL statement st-1 failed: PARSE_SYNTAX_ERROR at RECURSIVE"
    ) in captured.out
    assert "Open 4 fallback" in captured.err


def test_smoke_cte_records_an_unsupported_feature_as_the_limit(
    make_ctx, capsys
) -> None:  # type: ignore[no-untyped-def]
    error = "[UNSUPPORTED_FEATURE.RECURSIVE_CTE] not supported"
    statements = FakeStatements(cte=_response(error=error))
    assert smoke.smoke_cte(make_ctx(CTE_ENV, workspace=_workspace(statements))) == 1
    assert "RESULT FAIL: Recursive CTE is not supported" in capsys.readouterr().out


def test_smoke_cte_raises_other_errors_with_their_message(make_ctx, capsys) -> None:  # type: ignore[no-untyped-def]
    error = "[INSUFFICIENT_PERMISSIONS] User does not have USE CATALOG"
    statements = FakeStatements(cte=_response(error=error))
    ctx = make_ctx(CTE_ENV, workspace=_workspace(statements))
    with pytest.raises(InfraError) as caught:
        smoke.smoke_cte(ctx)
    assert str(caught.value) == (
        f"Recursive CTE query failed: SQL statement st-1 failed: {error}"
    )
    captured = capsys.readouterr()
    assert "not supported" not in captured.out
    assert "Open 4 fallback" not in captured.err
    [log] = ctx.log_dir.glob("databricks_smoke_recursive_cte_*.log")
    text = log.read_text()
    assert f"RESULT FAIL: {caught.value}" in text
    assert "not supported" not in text


def test_smoke_cte_joins_statements_with_a_terminator(
    make_ctx, tmp_path, monkeypatch
) -> None:  # type: ignore[no-untyped-def]
    sql = tmp_path / "two.sql"
    sql.write_text("-- two statements\nSELECT 1;\nSELECT 2;\n")
    monkeypatch.setattr(smoke, "CTE_SQL", sql)
    statements = FakeStatements()
    assert smoke.smoke_cte(make_ctx(CTE_ENV, workspace=_workspace(statements))) == 0
    assert statements.statements[1] == "SELECT 1;\nSELECT 2"


def test_smoke_cte_goes_on_without_the_version_or_warehouse(make_ctx, capsys) -> None:  # type: ignore[no-untyped-def]
    workspace = _workspace(
        FakeStatements(version=_response(error="no such function")),
        FakeWarehouses(error=NotFound("warehouse wh-1 not found")),
    )
    assert smoke.smoke_cte(make_ctx(CTE_ENV, workspace=workspace)) == 0
    captured = capsys.readouterr()
    assert "WARN: warehouses get wh-1 failed: warehouse wh-1 not found" in captured.err
    assert "no such function" in captured.err
    assert "RESULT INFO: Warehouse DBSQL version: unknown" in captured.out
    assert "RESULT PASS" in captured.out


def test_smoke_cte_dry_run_calls_nothing(make_ctx, capsys) -> None:  # type: ignore[no-untyped-def]
    ctx = make_ctx(CTE_ENV, dry_run=True)
    assert smoke.smoke_cte(ctx) == 0
    captured = capsys.readouterr()
    assert "[dry-run] Would ask: Run the recursive CTE smoke test" in captured.err
    assert "+ warehouses get wh-1" in captured.err
    assert "+ SQL on warehouse wh-1: WITH RECURSIVE" in captured.err
    assert 'Rows: [["<dry-run>"]]' in captured.err
    assert "RESULT INFO: Warehouse DBSQL version: <dry-run>" in captured.out
    assert "PASS" not in captured.out
    assert not ctx.log_dir.exists()


def test_smoke_cte_needs_the_warehouse(make_ctx) -> None:  # type: ignore[no-untyped-def]
    with pytest.raises(InfraError, match="DATABRICKS_WAREHOUSE_ID"):
        smoke.smoke_cte(make_ctx())


def test_cli_parses_smoke_cte() -> None:
    args = cli.build_parser().parse_args(["databricks", "smoke-cte", "--yes"])
    assert (args.command, args.yes) == ("smoke-cte", True)
