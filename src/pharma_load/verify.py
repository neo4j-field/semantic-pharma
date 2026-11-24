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
Databricks, and its fingerprints are also compared with the Lakehouse's. A
OneLake foreign catalog has no ``information_schema``, so its tables are
listed with ``SHOW TABLES`` and its columns read with ``DESCRIBE TABLE``.

On Databricks, a table with a row filter skips its ``row_count`` and
``fingerprint`` checks, and a masked column is left out of its table's
fingerprint. The admin running verify sees the governed values, not the loaded
ones, so those checks are reported as skipped instead of failed.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from typing import Any

import duckdb
import pyarrow.parquet as pq

from pharma_load.engines import DuckDbEngine, EngineError, Row, SqlEngine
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

log = logging.getLogger(__name__)

MANIFEST = "manifest"
FOREIGN = "foreign_catalog"
ROW_FILTER = "row filter"
COLUMN_MASK = "column mask"

TableRef = tuple[str, str, str]


@dataclass(frozen=True)
class Check:
    """One verify check. A skipped check passes and names why in ``skipped``."""

    target: str
    table: str
    name: str
    ok: bool
    detail: str = ""
    skipped: str | None = None


def _governed_skip(target: str, table: str, name: str, reason: str) -> Check:
    return Check(
        target, table, name, True, f"governed ({reason})", f"governed: {reason}"
    )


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

    def skipped(self) -> list[Check]:
        return [check for check in self.checks if check.skipped]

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


@dataclass(frozen=True)
class CatalogReader:
    """How one target lists its tables and reads their columns.

    ``columns`` returns rows shaped like ``Dialect.columns_sql``: (name, type,
    precision, scale, comment). ``table_names`` returns the lower-case table
    names in one schema.
    """

    columns: Callable[[SqlEngine, TableRef], list[Row]]
    table_names: Callable[[SqlEngine, str, str], set[str]]


def _schema_columns(engine: SqlEngine, ref: TableRef) -> list[Row]:
    return engine.query(engine.dialect.columns_sql(*ref))


def _schema_table_names(engine: SqlEngine, catalog: str, schema: str) -> set[str]:
    rows = engine.query(engine.dialect.list_tables_sql(catalog, schema))
    return {str(row[0]).lower() for row in rows}


def show_tables_sql(engine: SqlEngine, catalog: str, schema: str) -> str:
    dialect = engine.dialect
    return f"SHOW TABLES IN {dialect.quote(catalog)}.{dialect.quote(schema)}"


def describe_table_sql(engine: SqlEngine, ref: TableRef) -> str:
    return f"DESCRIBE TABLE {engine.dialect.table_ref(*ref)}"


def parse_show_tables(rows: list[Row]) -> set[str]:
    """Lower-case table names from SHOW TABLES rows.

    Databricks returns rows of (database, tableName, isTemporary). Temporary
    views belong to the session, not the schema, so they are left out.
    """
    return {str(row[1]).lower() for row in rows if not row[2]}


def parse_describe(rows: list[Row]) -> list[Row]:
    """Turn DESCRIBE TABLE rows of (col_name, data_type, comment) into column rows.

    The columns end at the first blank or ``#`` row, where the partition and
    metadata sections begin. Precision and scale are None because data_type
    spells them out, as in ``decimal(18,6)``.
    """
    columns: list[Row] = []
    for row in rows:
        name = "" if row[0] is None else str(row[0]).strip()
        if not name or name.startswith("#"):
            break
        comment = row[2] if len(row) > 2 else None
        columns.append((name, str(row[1]), None, None, comment))
    return columns


def _described_columns(engine: SqlEngine, ref: TableRef) -> list[Row]:
    return parse_describe(engine.query(describe_table_sql(engine, ref)))


def _shown_table_names(engine: SqlEngine, catalog: str, schema: str) -> set[str]:
    return parse_show_tables(engine.query(show_tables_sql(engine, catalog, schema)))


INFORMATION_SCHEMA = CatalogReader(_schema_columns, _schema_table_names)
# A OneLake foreign catalog has no information_schema, and
# system.information_schema lags behind it, so it is read with SHOW TABLES and
# DESCRIBE TABLE instead.
SHOW_AND_DESCRIBE = CatalogReader(_described_columns, _shown_table_names)


def _lower(ref: TableRef) -> TableRef:
    catalog, schema, table = ref
    return (catalog.lower(), schema.lower(), table.lower())


@dataclass(frozen=True)
class Governance:
    """Row filters and column masks on Databricks tables, by lower-case name."""

    row_filters: frozenset[TableRef] = frozenset()
    masks: frozenset[tuple[str, str, str, str]] = frozenset()

    def has_row_filter(self, ref: TableRef) -> bool:
        return _lower(ref) in self.row_filters

    def masked_columns(self, ref: TableRef) -> set[str]:
        key = _lower(ref)
        return {
            column
            for catalog, schema, table, column in self.masks
            if (catalog, schema, table) == key
        }


NO_GOVERNANCE = Governance()


def _governance_sql(engine: SqlEngine, catalog: str, view: str) -> str:
    return f"SELECT * FROM {engine.dialect.quote(catalog)}.information_schema.{view}"


def read_governance(engine: SqlEngine, catalogs: list[str]) -> Governance:
    """Read the row filters and column masks set in the given catalogs.

    This reads each catalog's own ``information_schema.row_filters`` and
    ``column_masks``, Unity Catalog's record of what is set, with one query
    per view and catalog. DESCRIBE TABLE EXTENDED would take a query per table,
    and the layout of its governance rows varies between runtime versions. A
    catalog's own information_schema holds only that catalog, so the query
    needs no filter. The columns are read by position (catalog, schema, table,
    then the masked column) because that order is the same however the views
    spell the names (table_catalog or catalog_name).

    When the lookup fails, for a missing permission or on an engine without
    these views, nothing is skipped and one warning is logged, so a real load
    failure is never reported as governed.
    """
    filters: set[TableRef] = set()
    masks: set[tuple[str, str, str, str]] = set()
    try:
        for catalog in catalogs:
            for row in engine.query(_governance_sql(engine, catalog, "row_filters")):
                filters.add(_lower((str(row[0]), str(row[1]), str(row[2]))))
            for row in engine.query(_governance_sql(engine, catalog, "column_masks")):
                table = _lower((str(row[0]), str(row[1]), str(row[2])))
                masks.add((*table, str(row[3]).lower()))
    except EngineError as err:
        log.warning(
            "could not read row filters and column masks, so no check is "
            "skipped as governed: %s",
            err,
        )
        return NO_GOVERNANCE
    return Governance(frozenset(filters), frozenset(masks))


def _unmasked(fingerprint: TableFingerprint, masked: set[str]) -> TableFingerprint:
    """The fingerprint without its masked columns."""
    if not masked:
        return fingerprint
    columns = tuple(c for c in fingerprint.columns if c.name.lower() not in masked)
    return TableFingerprint(fingerprint.row_count, columns)


def verify_tables(
    target: str,
    tables: list[TableSpec],
    engine: SqlEngine,
    expected: dict[str, TableFingerprint],
    ref_for: Callable[[TableSpec], TableRef],
    *,
    check_comments: bool,
    reader: CatalogReader = INFORMATION_SCHEMA,
    governance: Governance = NO_GOVERNANCE,
) -> TargetResult:
    """Check every table on one engine against the expected fingerprints.

    A table with a row filter skips its row_count and fingerprint checks, and
    a masked column is left out of the fingerprint comparison.
    """
    result = TargetResult()
    dialect = engine.dialect
    for table in tables:
        name = table.qualified_name
        ref = ref_for(table)
        try:
            rows = reader.columns(engine, ref)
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
        if governance.has_row_filter(ref):
            result.checks += [
                _governed_skip(target, name, "row_count", ROW_FILTER),
                _governed_skip(target, name, "fingerprint", ROW_FILTER),
            ]
            continue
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
        masked = governance.masked_columns(ref)
        problems = diff_fingerprints(
            _unmasked(want, masked), _unmasked(fingerprint, masked)
        )
        result.checks.append(
            Check(target, name, "fingerprint", not problems, "; ".join(problems))
        )
        result.checks.extend(
            _governed_skip(target, name, f"fingerprint.{column.name}", COLUMN_MASK)
            for column in table.columns
            if column.name.lower() in masked
        )
    result.checks.extend(_check_extra_tables(target, tables, engine, ref_for, reader))
    return result


def _check_extra_tables(
    target: str,
    tables: list[TableSpec],
    engine: SqlEngine,
    ref_for: Callable[[TableSpec], TableRef],
    reader: CatalogReader,
) -> list[Check]:
    wanted: dict[tuple[str, str], set[str]] = {}
    for table in tables:
        catalog, schema, name = ref_for(table)
        wanted.setdefault((catalog, schema), set()).add(name.lower())
    checks = []
    for (catalog, schema), names in sorted(wanted.items()):
        try:
            found = reader.table_names(engine, catalog, schema)
        except EngineError as err:
            checks.append(
                Check(target, f"{catalog}.{schema}", "extra_tables", False, str(err))
            )
            continue
        extra = sorted(found - names)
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
            governance=read_governance(
                dbx_engine, sorted({table.catalog.lower() for table in dbx_tables})
            ),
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
                reader=SHOW_AND_DESCRIBE,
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
