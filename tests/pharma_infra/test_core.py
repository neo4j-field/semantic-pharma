"""``pharma_infra.core``: SQL templates and ``run_sql`` with a fake SDK client."""

from __future__ import annotations

from dataclasses import dataclass, field
from types import SimpleNamespace
from typing import Any

import pytest
from databricks.sdk.service.sql import StatementState

from pharma_infra.core.context import InfraConfigError, InfraError
from pharma_infra.core.databricks import run_sql
from pharma_infra.core.templates import render_sql, split_sql


def test_render_sql_fills_and_fails_on_a_missing_name() -> None:
    assert render_sql(
        "USE {{CATALOG}}.{{SCHEMA}}", {"CATALOG": "c", "SCHEMA": "s"}
    ) == ("USE c.s")
    with pytest.raises(InfraConfigError, match=r"t.sql: \{\{SCHEMA\}\} has no value"):
        render_sql("USE {{SCHEMA}}", {}, "t.sql")


def test_split_sql_drops_comments_and_splits_at_line_ends() -> None:
    text = "-- header\nGRANT a ON b TO `x`;\n  -- note\nSELECT 'a;b' ;\nSELECT 1"
    assert split_sql(text) == ["GRANT a ON b TO `x`", "SELECT 'a;b'", "SELECT 1"]


def _response(
    state: StatementState, rows: list[list[Any]] | None = None, chunks: int = 1
) -> Any:
    return SimpleNamespace(
        statement_id="st-1",
        status=SimpleNamespace(state=state, error=SimpleNamespace(message="bad table")),
        result=SimpleNamespace(data_array=rows),
        manifest=SimpleNamespace(total_chunk_count=chunks),
    )


@dataclass
class FakeStatements:
    first: Any
    polls: list[Any] = field(default_factory=list)
    chunks: dict[int, list[list[Any]]] = field(default_factory=dict)
    executed: list[dict[str, Any]] = field(default_factory=list)

    def execute_statement(self, **kwargs: Any) -> Any:
        self.executed.append(kwargs)
        return self.first

    def get_statement(self, statement_id: str) -> Any:
        return self.polls.pop(0)

    def get_statement_result_chunk_n(self, statement_id: str, index: int) -> Any:
        return SimpleNamespace(data_array=self.chunks[index])


def _client(api: FakeStatements) -> Any:
    return SimpleNamespace(statement_execution=api)


def test_run_sql_polls_and_joins_chunks(make_ctx) -> None:  # type: ignore[no-untyped-def]
    api = FakeStatements(
        first=_response(StatementState.PENDING),
        polls=[_response(StatementState.SUCCEEDED, [["a"]], chunks=2)],
        chunks={1: [["b"]]},
    )
    ctx = make_ctx(workspace=_client(api))
    assert run_sql(ctx, "SELECT x", warehouse_id="wh") == [["a"], ["b"]]
    assert api.executed[0]["warehouse_id"] == "wh"
    assert api.executed[0]["wait_timeout"] == "50s"


def test_run_sql_raises_the_statement_error(make_ctx) -> None:  # type: ignore[no-untyped-def]
    api = FakeStatements(first=_response(StatementState.FAILED))
    with pytest.raises(InfraError, match="st-1 failed: bad table"):
        run_sql(make_ctx(workspace=_client(api)), "SELECT x", warehouse_id="wh")


def test_run_sql_gives_up_after_polling(make_ctx) -> None:  # type: ignore[no-untyped-def]
    running = _response(StatementState.RUNNING)
    api = FakeStatements(first=running, polls=[running] * 200)
    with pytest.raises(InfraError, match="did not finish"):
        run_sql(make_ctx(workspace=_client(api)), "SELECT x", warehouse_id="wh")


def test_run_sql_dry_run_calls_nothing(make_ctx, capsys) -> None:  # type: ignore[no-untyped-def]
    ctx = make_ctx(dry_run=True)
    assert run_sql(ctx, "GRANT x", warehouse_id="wh") == []
    assert run_sql(ctx, "SHOW x", warehouse_id="wh", changes=False,
                   placeholder=[["p"]]) == [["p"]]  # fmt: skip
    assert "+ SQL on warehouse wh: GRANT x" in capsys.readouterr().err
