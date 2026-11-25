"""Turn transcript and query history rows into auditable calls."""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from typing import Any

from pharma_eval.scoring.audit_history import HistoryStatement
from pharma_eval.scoring.audit_models import AuditCall, AuditStatement
from pharma_semantic.shared.tool_contract import Platform


def _normal_sql(sql: str) -> str:
    return " ".join(sql.split()).rstrip(";").lower()


def _result_tables(result: Any) -> tuple[list[str], list[list[Any]]]:
    """Columns and rows from a run_sql, Genie or describe_table result."""
    if not isinstance(result, dict):
        return [], []
    if "columns" in result and "rows" in result:
        cols = [str(c) for c in result.get("columns") or []]
        return cols, [list(r) for r in result.get("rows") or []]
    samples = result.get("sample_rows") or []
    if samples and isinstance(samples[0], dict):
        cols = [str(c) for c in samples[0]]
        return cols, [[s.get(c) for c in cols] for s in samples]
    return [], []


def _statement(entry: Mapping[str, Any], envelope_error: str | None) -> AuditStatement:
    """A meta.sql entry. One without a row count did not finish when the call failed."""
    error = entry.get("error")
    rows = entry.get("rows_returned")
    if error is None and rows is None and envelope_error is not None:
        error = envelope_error
    return AuditStatement(
        sql=str(entry["sql"]),
        error=None if error is None else str(error),
        rows_returned=None if rows is None else int(rows),
        platform=entry.get("platform"),
    )


def calls_from_transcript(transcript: dict[str, Any]) -> list[AuditCall]:
    """One AuditCall per tool call, with every SQL statement from its C3 envelope."""
    calls = []
    for index, call in enumerate(transcript.get("tool_calls", [])):
        envelope = call.get("envelope") or {}
        tool_input = call.get("input") or {}
        error = envelope.get("error")
        statements = [
            _statement(s, error)
            for s in (envelope.get("meta") or {}).get("sql") or []
            if s.get("sql")
        ]
        if call.get("name") == "run_sql" and not statements and tool_input.get("sql"):
            statements = [
                AuditStatement(
                    sql=str(tool_input["sql"]),
                    error=error,
                    platform=tool_input.get("platform"),
                )
            ]
        tables = [
            str(tool_input[key]) for key in ("table", "object") if tool_input.get(key)
        ]
        columns, rows = _result_tables(envelope.get("result"))
        calls.append(
            AuditCall(
                index=index,
                tool=str(call.get("name", "")),
                source="genie" if call.get("name") == "genie_ask" else "agent",
                statements=statements,
                tables=tables,
                error=error,
                columns=columns,
                rows=rows,
                platform=tool_input.get("platform"),
            )
        )
    return calls


def history_calls(
    history: Sequence[HistoryStatement], known_sql: Iterable[str], start_index: int
) -> list[AuditCall]:
    """History statements the transcript lacks, such as Genie internals."""
    seen = {_normal_sql(s) for s in known_sql}
    calls = []
    for offset, row in enumerate(h for h in history if _normal_sql(h.sql) not in seen):
        failed = row.status.upper() not in {"FINISHED", "SUCCEEDED", "SUCCESS"}
        calls.append(
            AuditCall(
                index=start_index + offset,
                tool="query_history",
                source="history",
                statements=[
                    AuditStatement(
                        sql=row.sql,
                        error=row.status if failed else None,
                        platform=Platform.DATABRICKS.value,
                    )
                ],
                error=row.status if failed else None,
            )
        )
    return calls
