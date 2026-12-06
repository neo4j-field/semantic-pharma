"""The warehouse runner arm N's data tools are given, and input binding.

The graph holds no warehouse rows. A tool that returns data binds its inputs
into SQL and runs it on the bench warehouse with the runner the harness passes
in, the one ``run_sql`` uses. The runner has the shape of the harness
``SqlBackend``, so this package imports nothing from the harness.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Protocol

from sqlglot import exp

from pharma_semantic.shared.tool_contract import (
    ROW_LIMIT,
    TIMEOUT_S,
    Platform,
    StatementStamp,
    ToolMeta,
)
from pharma_settings.resources import ResourceNames


class QueryRows(Protocol):
    columns: list[str]
    rows: list[list[Any]]
    truncated: bool


class Runner(Protocol):
    """The shape of the harness ``SqlBackend.execute``. ``principal`` is ``Any``
    because the harness's principal type is narrower than any type this package
    can name, and a protocol parameter must accept it."""

    def execute(
        self,
        sql: str,
        principal: Any,  # noqa: ANN401
        max_rows: int,
        timeout_s: int,
    ) -> QueryRows: ...


class _Principal(Protocol):
    @property
    def name(self) -> str: ...


class Context(Protocol):
    """The part of the harness ``ToolContext`` the data tools read."""

    @property
    def principal(self) -> _Principal: ...


@dataclass(frozen=True)
class Warehouse:
    """A runner and the exception types it raises for a failed statement."""

    runner: Runner
    error_types: tuple[type[Exception], ...] = ()

    def run(self, sql: str, ctx: Context, meta: ToolMeta) -> QueryRows:
        """Run one statement as the caller's principal and stamp it in ``meta``.
        A failed statement is stamped, then its error is raised again."""
        stamp = StatementStamp(Platform.DATABRICKS, sql, ctx.principal.name)
        try:
            out = self.runner.execute(sql, ctx.principal, ROW_LIMIT, TIMEOUT_S)
        except self.error_types as exc:
            meta.sql.append(stamp.failed(str(exc)))
            raise
        meta.rows_returned = (meta.rows_returned or 0) + len(out.rows)
        meta.truncated = meta.truncated or out.truncated
        meta.sql.append(stamp.ok(len(out.rows)))
        return out


def literal(value: str | None) -> str:
    """A Databricks SQL literal for a validated input value."""
    if value is None:
        return "NULL"
    return exp.Literal.string(value).sql(dialect="databricks")


def bind(text: str, values: Mapping[str, str | None]) -> str:
    """``text`` with each ``:<input>`` marker replaced by its value's literal and
    the catalog names resolved for this deployment. Longest name first, so no
    input rewrites the start of a longer one."""
    for name in sorted(values, key=len, reverse=True):
        text = text.replace(f":{name}", literal(values[name]))
    return ResourceNames.from_env().physical(text)
