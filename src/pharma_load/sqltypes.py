"""Type mapping from the manifest's Databricks SQL type names to every target.

The manifest declares column types with Databricks SQL names. This module maps
each one to the Arrow type the parquet file must carry, the Delta type a Fabric
Lakehouse table gets from ``fab table load`` and the T-SQL type the Lakehouse
SQL analytics endpoint reports.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass

import pyarrow as pa
import pyarrow.types as pat

_DECIMAL_RE = re.compile(r"^DECIMAL(?:\((\d+),(\d+)\))?$")
_DEFAULT_DECIMAL = (10, 0)

SIMPLE_TYPES: frozenset[str] = frozenset(
    {"STRING", "INT", "BIGINT", "DOUBLE", "DATE", "TIMESTAMP", "BOOLEAN"}
)

# Databricks type name -> (Lakehouse Delta type, SQL analytics endpoint type).
LAKEHOUSE_TYPES: dict[str, tuple[str, str]] = {
    "STRING": ("string", "varchar(8000)"),
    "INT": ("int", "int"),
    "BIGINT": ("bigint", "bigint"),
    "DOUBLE": ("double", "float"),
    "DECIMAL": ("decimal(p,s)", "decimal(p,s)"),
    "DATE": ("date", "date"),
    "TIMESTAMP": ("timestamp", "datetime2(6)"),
    "BOOLEAN": ("boolean", "bit"),
}


@dataclass(frozen=True)
class SqlType:
    """A column type in the manifest's Databricks SQL vocabulary."""

    name: str
    precision: int | None = None
    scale: int | None = None

    def __str__(self) -> str:
        if self.name == "DECIMAL":
            return f"DECIMAL({self.precision},{self.scale})"
        return self.name


def parse_type(text: str) -> SqlType:
    """Parse a Databricks SQL type name such as ``DECIMAL(18, 6)``."""
    compact = re.sub(r"\s+", "", text).upper()
    if compact in SIMPLE_TYPES:
        return SqlType(compact)
    if match := _DECIMAL_RE.match(compact):
        if match.group(1) is None:
            return SqlType("DECIMAL", *_DEFAULT_DECIMAL)
        return SqlType("DECIMAL", int(match.group(1)), int(match.group(2)))
    raise ValueError(f"unsupported column type {text!r}")


def lakehouse_delta_type(sql_type: SqlType) -> str:
    """The Delta type a Lakehouse table holds for this column."""
    if sql_type.name == "DECIMAL":
        return f"decimal({sql_type.precision},{sql_type.scale})"
    return LAKEHOUSE_TYPES[sql_type.name][0]


def sql_endpoint_type(sql_type: SqlType) -> str:
    """The T-SQL type the Lakehouse SQL analytics endpoint reports."""
    if sql_type.name == "DECIMAL":
        return f"decimal({sql_type.precision},{sql_type.scale})"
    return LAKEHOUSE_TYPES[sql_type.name][1]


def arrow_type(sql_type: SqlType) -> pa.DataType:
    """The Arrow type a parquet column should carry for this SQL type."""
    match sql_type.name:
        case "STRING":
            return pa.string()
        case "INT":
            return pa.int32()
        case "BIGINT":
            return pa.int64()
        case "DOUBLE":
            return pa.float64()
        case "DECIMAL":
            assert sql_type.precision is not None
            assert sql_type.scale is not None
            return pa.decimal128(sql_type.precision, sql_type.scale)
        case "DATE":
            return pa.date32()
        case "TIMESTAMP":
            return pa.timestamp("us", tz="UTC")
        case "BOOLEAN":
            return pa.bool_()
    raise ValueError(f"unsupported column type {sql_type}")


def arrow_type_matches(sql_type: SqlType, actual: pa.DataType) -> bool:
    """True when a parquet column's Arrow type loads as ``sql_type``.

    Strings may use any Arrow string layout. Timestamps may use any unit.
    Every other type must match exactly, so an NDC stored as an integer or a
    date stored as a timestamp is caught before it reaches a platform.
    """
    match sql_type.name:
        case "STRING":
            return bool(
                pat.is_string(actual)
                or pat.is_large_string(actual)
                or pat.is_string_view(actual)
            )
        case "DATE":
            return bool(pat.is_date32(actual) or pat.is_date64(actual))
        case "TIMESTAMP":
            return bool(pat.is_timestamp(actual))
    return bool(actual == arrow_type(sql_type))


def check_parquet_schema(
    columns: Iterable[tuple[str, SqlType]], schema: pa.Schema
) -> list[str]:
    """List every way a parquet schema differs from the manifest columns."""
    problems: list[str] = []
    expected = list(columns)
    expected_names = {name for name, _ in expected}
    for name, sql_type in expected:
        index = schema.get_field_index(name)
        if index < 0:
            problems.append(f"column {name} is missing from the parquet file")
            continue
        actual = schema.field(index).type
        if not arrow_type_matches(sql_type, actual):
            problems.append(
                f"column {name} is {actual} in parquet, manifest says {sql_type}"
            )
    problems.extend(
        f"column {name} is in the parquet file but not in the manifest"
        for name in schema.names
        if name not in expected_names
    )
    return problems
