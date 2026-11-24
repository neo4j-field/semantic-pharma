"""DuckDB session over the generated parquet with both platforms attached.

Databricks tables resolve as pharma_demo.<schema>.<table>. Fabric tables resolve
as supply_demo.dbo.<TABLE>. Every query run through a Session is recorded with
its dialect (always DuckDB), catalog and row count, so a golden answer can list
the SQL behind it.
"""

from __future__ import annotations

import datetime as dt
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import duckdb

from pharma_data.spec import DATABRICKS, DATABRICKS_CATALOG, SPECS

FABRIC_CATALOG = "supply_demo"
DIALECT = "duckdb"

Row = tuple[Any, ...]


def _quote(path: Path) -> str:
    return "'" + str(path).replace("'", "''") + "'"


def connect(data: Path) -> duckdb.DuckDBPyConnection:
    """Open an in-memory DuckDB with a view per table in the manifest."""
    con = duckdb.connect()
    con.execute(f"ATTACH ':memory:' AS {DATABRICKS_CATALOG}")
    con.execute(f"ATTACH ':memory:' AS {FABRIC_CATALOG}")
    for spec in SPECS.values():
        catalog = DATABRICKS_CATALOG if spec.platform == DATABRICKS else FABRIC_CATALOG
        con.execute(f"CREATE SCHEMA IF NOT EXISTS {catalog}.{spec.schema}")
        source = _quote(data / spec.path)
        con.execute(
            f"CREATE VIEW {catalog}.{spec.schema}.{spec.name} AS "
            f"SELECT * FROM read_parquet({source})"
        )
    return con


def load_manifest(data: Path) -> dict[str, Any]:
    manifest: dict[str, Any] = json.loads((data / "manifest.json").read_text())
    return manifest


def load_knowledge(data: Path, name: str) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = json.loads(
        (data / "knowledge" / f"{name}.json").read_text()
    )
    return records


def plain(value: Any) -> Any:
    """Convert a DuckDB value to a JSON-friendly Python value."""
    if isinstance(value, dt.date):
        return value.isoformat()
    return value


@dataclass
class Session:
    """A DuckDB connection that records each query it runs."""

    con: duckdb.DuckDBPyConnection
    log: list[dict[str, Any]] = field(default_factory=list)

    def run(self, platform: str, sql: str) -> list[Row]:
        """Run sql and log it as DuckDB SQL over the platform's catalog."""
        sql = " ".join(sql.split())
        rows = self.con.execute(sql).fetchall()
        catalog = DATABRICKS_CATALOG if platform == DATABRICKS else FABRIC_CATALOG
        self.log.append(
            {"dialect": DIALECT, "catalog": catalog, "sql": sql, "rows": len(rows)}
        )
        return [tuple(plain(v) for v in row) for row in rows]

    def take(self) -> list[dict[str, Any]]:
        """Return the queries recorded since the last call and clear the log."""
        out, self.log = self.log, []
        return out
