"""Verify that each platform holds exactly the manifest's data.

The expected side is computed with DuckDB over the parquet files. Each platform
is then checked table by table:

- ``exists``: the table is present.
- ``types``: every column has the manifest type, read back from the catalog.
- ``comments``: on Databricks, the table and column comments equal the
  manifest's, and empty manifest comments stay empty.
- ``row_count`` and ``fingerprint``: see ``pharma_load.fingerprint``.
- ``extra_tables``: no schema holds a table the manifest does not list.

The ``supply_demo`` foreign catalog is checked the same way through
Databricks, and its fingerprints are also compared with the Lakehouse's.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from typing import Any

import duckdb
import pyarrow.parquet as pq

from pharma_load.engines import DuckDbEngine, EngineError, SqlEngine
from pharma_load.fingerprint import (
    TableFingerprint,
    diff_fingerprints,
    fingerprint_sql,
    parse_fingerprint,
)
from pharma_load.manifest import Manifest, TableSpec
from pharma_load.sqltypes import check_parquet_schema
from pharma_semantic.shared.manifest import FEDERATED_CATALOG as FOREIGN_CATALOG
from pharma_semantic.shared.tool_contract import Platform

MANIFEST = "manifest"
FOREIGN = "foreign_catalog"

TableRef = tuple[str, str, str]


@dataclass(frozen=True)
class Check:
    target: str
    table: str
    name: str
    ok: bool
    detail: str = ""


@dataclass
class VerifyReport:
    manifest_hash: str
    checks: list[Check] = field(default_factory=list)
    fingerprints: dict[str, dict[str, str]] = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return bool(self.checks) and all(check.ok for check in self.checks)

    def failures(self) -> list[Check]:
        return [check for check in self.checks if not check.ok]

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "manifest_hash": self.manifest_hash,
            "checks": [asdict(check) for check in self.checks],
            "fingerprints": self.fingerprints,
        }


@dataclass
class TargetResult:
    checks: list[Check] = field(default_factory=list)
    fingerprints: dict[str, TableFingerprint] = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return all(check.ok for check in self.checks)


def expected_fingerprints(manifest: Manifest) -> TargetResult:
    """Fingerprint every parquet file with DuckDB and check it against the manifest."""
    result = TargetResult()
    with duckdb.connect() as connection:
        engine = DuckDbEngine(connection)
        for table in manifest.tables:
            name = table.qualified_name
            if not table.path.is_file():
                result.checks.append(
                    Check(MANIFEST, name, "exists", False, str(table.path))
                )
                continue
            schema = pq.read_schema(table.path)
            problems = check_parquet_schema(
                [(column.name, column.type) for column in table.columns], schema
            )
            result.checks.append(
                Check(MANIFEST, name, "types", not problems, "; ".join(problems))
            )
            if problems:
                # The fingerprint SQL assumes the manifest types, for example
                # LIKE on a STRING column, so a mistyped file is not fingerprinted.
                continue
            source = f"read_parquet({engine.dialect.literal(str(table.path))})"
            row = engine.query(fingerprint_sql(source, table.columns, engine.dialect))[
                0
            ]
            fingerprint = parse_fingerprint(row, table.columns)
            result.fingerprints[name] = fingerprint
            result.checks.append(
                Check(
                    MANIFEST,
                    name,
                    "row_count",
                    fingerprint.row_count == table.row_count,
                    f"manifest {table.row_count}, parquet {fingerprint.row_count}",
                )
            )
    return result


def _check_types(
    target: str, table: TableSpec, rows: list[tuple[Any, ...]], engine: SqlEngine
) -> Check:
    expected = {column.name.lower(): str(column.type) for column in table.columns}
    actual = {
        str(row[0]).lower(): engine.dialect.canonical_type(str(row[1]), row[2], row[3])
        for row in rows
    }
    problems = [f"{name} missing" for name in expected if name not in actual]
    problems += [f"{name} not in manifest" for name in actual if name not in expected]
    problems += [
        f"{name} is {actual[name]}, expected {want}"
        for name, want in expected.items()
        if name in actual and actual[name] != want
    ]
    return Check(
        target, table.qualified_name, "types", not problems, "; ".join(problems)
    )


def _check_comments(
    target: str,
    table: TableSpec,
    ref: TableRef,
    rows: list[tuple[Any, ...]],
    engine: SqlEngine,
) -> Check:
    problems = []
    sql = engine.dialect.table_comment_sql(*ref)
    if sql is not None:
        found = engine.query(sql)
        actual = (found[0][0] if found else None) or ""
        if actual != table.comment:
            problems.append(f"table comment is {actual!r}, expected {table.comment!r}")
    actual_columns = {str(row[0]).lower(): row[4] or "" for row in rows}
    for column in table.columns:
        actual = actual_columns.get(column.name.lower(), "")
        if actual != column.comment:
            problems.append(
                f"{column.name} comment is {actual!r}, expected {column.comment!r}"
            )
    return Check(
        target, table.qualified_name, "comments", not problems, "; ".join(problems)
    )


def verify_tables(
    target: str,
    tables: list[TableSpec],
    engine: SqlEngine,
    expected: dict[str, TableFingerprint],
    ref_for: Callable[[TableSpec], TableRef],
    *,
    check_comments: bool,
) -> TargetResult:
    """Check every table on one engine against the expected fingerprints."""
    result = TargetResult()
    dialect = engine.dialect
    for table in tables:
        name = table.qualified_name
        ref = ref_for(table)
        try:
            rows = engine.query(dialect.columns_sql(*ref))
        except EngineError as err:
            result.checks.append(Check(target, name, "exists", False, str(err)))
            continue
        if not rows:
            result.checks.append(Check(target, name, "exists", False, ".".join(ref)))
            continue
        result.checks.append(Check(target, name, "exists", True, ".".join(ref)))
        result.checks.append(_check_types(target, table, rows, engine))
        if check_comments and dialect.supports_comments:
            result.checks.append(_check_comments(target, table, ref, rows, engine))
        try:
            sql = fingerprint_sql(dialect.table_ref(*ref), table.columns, dialect)
            fingerprint = parse_fingerprint(engine.query(sql)[0], table.columns)
        except EngineError as err:
            result.checks.append(Check(target, name, "fingerprint", False, str(err)))
            continue
        result.fingerprints[name] = fingerprint
        want = expected.get(name)
        if want is None:
            result.checks.append(
                Check(target, name, "fingerprint", False, "no expected value")
            )
            continue
        result.checks.append(
            Check(
                target,
                name,
                "row_count",
                fingerprint.row_count == want.row_count,
                f"expected {want.row_count}, got {fingerprint.row_count}",
            )
        )
        problems = diff_fingerprints(want, fingerprint)
        result.checks.append(
            Check(target, name, "fingerprint", not problems, "; ".join(problems))
        )
    result.checks.extend(_check_extra_tables(target, tables, engine, ref_for))
    return result


def _check_extra_tables(
    target: str,
    tables: list[TableSpec],
    engine: SqlEngine,
    ref_for: Callable[[TableSpec], TableRef],
) -> list[Check]:
    wanted: dict[tuple[str, str], set[str]] = {}
    for table in tables:
        catalog, schema, name = ref_for(table)
        wanted.setdefault((catalog, schema), set()).add(name.lower())
    checks = []
    for (catalog, schema), names in sorted(wanted.items()):
        try:
            rows = engine.query(engine.dialect.list_tables_sql(catalog, schema))
        except EngineError as err:
            checks.append(
                Check(target, f"{catalog}.{schema}", "extra_tables", False, str(err))
            )
            continue
        extra = sorted({str(row[0]).lower() for row in rows} - names)
        checks.append(
            Check(
                target,
                f"{catalog}.{schema}",
                "extra_tables",
                not extra,
                ", ".join(extra),
            )
        )
    return checks


def _with_wait(
    attempt: Callable[[], TargetResult],
    wait_s: float,
    poll_s: float,
    sleep: Callable[[float], None],
    clock: Callable[[], float],
) -> TargetResult:
    """Retry until every check passes or ``wait_s`` runs out.

    The Lakehouse SQL endpoint and the foreign catalog can lag a fresh load by
    minutes, so their checks are retried. The last attempt is returned.
    """
    deadline = clock() + wait_s
    result = attempt()
    while not result.ok and clock() < deadline:
        sleep(poll_s)
        result = attempt()
    return result


def _own_ref(table: TableSpec) -> TableRef:
    return (table.catalog, table.schema, table.name)


def _foreign_ref(table: TableSpec) -> TableRef:
    return (FOREIGN_CATALOG, table.schema, table.name)


def compare_to_lakehouse(
    tables: list[TableSpec],
    foreign: dict[str, TableFingerprint],
    lakehouse: dict[str, TableFingerprint],
) -> list[Check]:
    """Check the foreign catalog's fingerprints against the Lakehouse's own."""
    checks = []
    for table in tables:
        name = table.qualified_name
        if name not in foreign or name not in lakehouse:
            checks.append(
                Check(FOREIGN, name, "matches_lakehouse", False, "not fingerprinted")
            )
            continue
        problems = diff_fingerprints(lakehouse[name], foreign[name])
        checks.append(
            Check(FOREIGN, name, "matches_lakehouse", not problems, "; ".join(problems))
        )
    return checks


def run_verify(
    manifest: Manifest,
    *,
    databricks: SqlEngine | None = None,
    fabric: SqlEngine | None = None,
    check_foreign: bool = True,
    wait_s: float = 0,
    poll_s: float = 15,
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
) -> VerifyReport:
    """Verify the platforms whose engines are given.

    The foreign catalog check needs both engines because it compares the
    Databricks view of the Fabric tables with the Lakehouse itself.
    """
    report = VerifyReport(manifest_hash=manifest.manifest_hash)
    expected = expected_fingerprints(manifest)
    report.checks += expected.checks
    report.fingerprints[MANIFEST] = {
        k: v.digest() for k, v in expected.fingerprints.items()
    }
    dbx_tables = manifest.for_platform(Platform.DATABRICKS)
    fabric_tables = manifest.for_platform(Platform.FABRIC)

    if databricks is not None:
        dbx_engine = databricks
        result = verify_tables(
            Platform.DATABRICKS.value,
            dbx_tables,
            dbx_engine,
            expected.fingerprints,
            _own_ref,
            check_comments=True,
        )
        report.checks += result.checks
        report.fingerprints[Platform.DATABRICKS.value] = {
            k: v.digest() for k, v in result.fingerprints.items()
        }

    lakehouse: dict[str, TableFingerprint] = {}
    if fabric is not None:
        fabric_engine = fabric
        result = _with_wait(
            lambda: verify_tables(
                Platform.FABRIC.value,
                fabric_tables,
                fabric_engine,
                expected.fingerprints,
                _own_ref,
                check_comments=False,
            ),
            wait_s,
            poll_s,
            sleep,
            clock,
        )
        report.checks += result.checks
        lakehouse = result.fingerprints
        report.fingerprints[Platform.FABRIC.value] = {
            k: v.digest() for k, v in lakehouse.items()
        }

    if check_foreign and databricks is not None and fabric is not None:
        dbx_engine = databricks
        result = _with_wait(
            lambda: verify_tables(
                FOREIGN,
                fabric_tables,
                dbx_engine,
                expected.fingerprints,
                _foreign_ref,
                check_comments=False,
            ),
            wait_s,
            poll_s,
            sleep,
            clock,
        )
        report.checks += result.checks
        report.checks += compare_to_lakehouse(
            fabric_tables, result.fingerprints, lakehouse
        )
        report.fingerprints[FOREIGN] = {
            k: v.digest() for k, v in result.fingerprints.items()
        }
    return report
