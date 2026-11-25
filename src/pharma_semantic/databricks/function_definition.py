"""SQL table function definitions shared by the Databricks compilers."""

from __future__ import annotations

from dataclasses import dataclass

from pharma_semantic.databricks.common import (
    TOOLS_SCHEMA,
    CompileError,
    ident,
    sql_str,
)


@dataclass(frozen=True)
class FunctionParam:
    name: str
    sql_type: str
    required: bool
    json_type: str
    """The JSON type of the matching arm N input field."""


@dataclass(frozen=True)
class UcFunction:
    name: str
    params: tuple[FunctionParam, ...]
    returns: tuple[tuple[str, str], ...]
    comment: str
    body: str

    @property
    def fq_name(self) -> str:
        return f"{TOOLS_SCHEMA}.{self.name}"

    def create_sql(self) -> str:
        params = ",\n".join(
            f"  {p.name} {p.sql_type}" + ("" if p.required else " DEFAULT NULL")
            for p in self.params
        )
        cols = ",\n".join(f"  {ident(n)} {t}" for n, t in self.returns)
        return (
            f"CREATE OR REPLACE FUNCTION {self.fq_name}(\n{params}\n)\n"
            f"RETURNS TABLE (\n{cols}\n)\n"
            f"COMMENT {sql_str(self.comment)}\n"
            f"RETURN\n{self.body}"
        )


def _select(columns: tuple[tuple[str, str], ...], values: dict[str, str]) -> str:
    """A select list in the declared column order. Missing columns are typed nulls."""
    unknown = set(values) - {n for n, _ in columns}
    if unknown:
        raise CompileError(f"unknown output columns {sorted(unknown)}")
    return ",\n    ".join(
        f"{values.get(n, f'CAST(NULL AS {t})')} AS {ident(n)}" for n, t in columns
    )
