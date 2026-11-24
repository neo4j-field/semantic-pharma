"""Local fixture and fakes for the loader tests.

DuckDB stands in for both platforms:

- ``pharma_demo.duckdb`` is the Databricks workspace. Its catalog is
  ``pharma_demo`` and the fake UC volume is a local folder.
- ``SUPPLY_DEMO.duckdb`` is the Fabric Lakehouse. The fake ``fab`` CLI and the
  fake OneLake HTTP API both create its tables straight from the parquet, as
  the Lakehouse does.
- The ``supply_demo`` foreign catalog is the Lakehouse file attached read-only
  to the Databricks stand-in. ``FakeDatabricksEngine`` makes it behave like a
  OneLake foreign catalog: no information_schema, only SHOW TABLES and
  DESCRIBE TABLE.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any, BinaryIO
from urllib.parse import unquote, urlparse

import duckdb
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from pharma_load.cli import Clients
from pharma_load.dialects import Dialect, DuckDbDialect
from pharma_load.engines import DuckDbEngine, EngineError, Row
from pharma_load.fabric_loader import (
    CommandResult,
    FabCliLoader,
    FabricLoader,
    HttpResponse,
    OneLakeApiLoader,
)
from pharma_semantic.shared.manifest import FEDERATED_CATALOG

VOLUME = "/Volumes/pharma_demo/staging/load"
WORKSPACE = "semantic-pharma"
WORKSPACE_ID = "11111111-1111-1111-1111-111111111111"
LAKEHOUSE_ID = "22222222-2222-2222-2222-222222222222"
LAKEHOUSE_PATH = f"/v1/workspaces/{WORKSPACE_ID}/lakehouses/{LAKEHOUSE_ID}"
REFRESH_PATH = f"/v1/workspaces/{WORKSPACE_ID}/sqlEndpoints/sql-1/refreshMetadata"


@dataclass
class FixtureTable:
    platform: str
    namespace: str
    name: str
    comment: str
    columns: list[tuple[str, str, str]]
    data: pa.Table

    @property
    def rel_path(self) -> str:
        schema = self.namespace.split(".")[1]
        return f"{self.platform}/{schema}/{self.name}.parquet"


def _ts(*parts: int) -> datetime:
    return datetime(*parts, tzinfo=UTC)


def default_tables() -> list[FixtureTable]:
    utc_us = pa.timestamp("us", tz="UTC")
    return [
        FixtureTable(
            "databricks",
            "pharma_demo.core",
            "product",
            "Product master. One row per NDC, including the client's own.",
            [
                ("ndc11", "STRING", "11-digit NDC without dashes"),
                ("product_name", "STRING", ""),
                ("launch_date", "DATE", "First ship date"),
                ("list_price", "DECIMAL(12,2)", ""),
            ],
            pa.table(
                {
                    "ndc11": pa.array(["00101010105", "99101010105", "00002322730"]),
                    "product_name": pa.array(["Ozivant 10 mg", None, "Ozivant 20 mg"]),
                    "launch_date": pa.array(
                        [date(2019, 3, 1), date(2021, 7, 15), date(2019, 3, 1)]
                    ),
                    "list_price": pa.array(
                        [Decimal("412.50"), Decimal("0.00"), Decimal("825.00")],
                        pa.decimal128(12, 2),
                    ),
                }
            ),
        ),
        FixtureTable(
            "databricks",
            "pharma_demo.raw_3p",
            "rxt_wkly",
            "",
            [
                ("ndc11", "STRING", ""),
                ("week_ending", "DATE", ""),
                ("trx", "BIGINT", ""),
                ("nrx", "INT", ""),
            ],
            pa.table(
                {
                    "ndc11": pa.array(
                        ["00101010105", "00101010105", "99101010105", "00002322730"]
                    ),
                    "week_ending": pa.array(
                        [
                            date(2026, 9, 18),
                            date(2026, 9, 25),
                            date(2026, 9, 25),
                            date(2026, 9, 25),
                        ]
                    ),
                    "trx": pa.array([1200, 1250, 30, 4_000_000_000], pa.int64()),
                    "nrx": pa.array([300, None, 2, 41], pa.int32()),
                }
            ),
        ),
        FixtureTable(
            "databricks",
            "pharma_demo.mart",
            "dc_fill_rate",
            "Weekly fill rate by distribution center.",
            [
                ("dc_id", "STRING", ""),
                ("week_ending", "DATE", ""),
                ("fill_rate", "DOUBLE", "Share of ordered units shipped on time."),
                ("on_time", "BOOLEAN", ""),
                ("units", "DECIMAL(18,4)", ""),
                ("updated_at", "TIMESTAMP", ""),
            ],
            pa.table(
                {
                    "dc_id": pa.array(["DC-01", "DC-02", "DC-03"]),
                    "week_ending": pa.array([date(2026, 9, 25)] * 3),
                    "fill_rate": pa.array([0.9731, None, 1.0]),
                    "on_time": pa.array([True, False, None]),
                    "units": pa.array(
                        [Decimal("1520.2500"), None, Decimal("-3.0000")],
                        pa.decimal128(18, 4),
                    ),
                    "updated_at": pa.array(
                        [
                            _ts(2026, 9, 30, 23, 59, 59),
                            _ts(2026, 9, 30, 6, 0, 0),
                            None,
                        ],
                        utc_us,
                    ),
                }
            ),
        ),
        FixtureTable(
            "fabric",
            "SUPPLY_DEMO.dbo",
            "MATERIAL_NDC_XREF",
            "",
            [
                ("MATERIAL_ID", "STRING", ""),
                ("NDC", "STRING", ""),
                ("EFF_FROM", "DATE", ""),
            ],
            pa.table(
                {
                    "MATERIAL_ID": pa.array(["M-1001", "M-1002", "M-2001"]),
                    "NDC": pa.array(
                        ["00101-0101-05", "99101-0101-05", "00002-3227-30"]
                    ),
                    "EFF_FROM": pa.array(
                        [date(2019, 1, 1), date(2021, 6, 1), date(2019, 1, 1)]
                    ),
                }
            ),
        ),
        FixtureTable(
            "fabric",
            "SUPPLY_DEMO.dbo",
            "DC_INV",
            "",
            [
                ("DC_ID", "STRING", ""),
                ("MATERIAL_ID", "STRING", ""),
                ("SNAPSHOT_DATE", "DATE", ""),
                ("ON_HAND", "BIGINT", ""),
                ("ON_HOLD", "INT", ""),
            ],
            pa.table(
                {
                    "DC_ID": pa.array(["DC-01", "DC-02", "DC-01", "DC-03"]),
                    "MATERIAL_ID": pa.array(["M-1001", "M-1001", "M-1002", "M-2001"]),
                    "SNAPSHOT_DATE": pa.array([date(2026, 9, 30)] * 4),
                    "ON_HAND": pa.array([12000, 0, 450, 98000], pa.int64()),
                    "ON_HOLD": pa.array([0, 0, None, 1200], pa.int32()),
                }
            ),
        ),
        FixtureTable(
            "fabric",
            "SUPPLY_DEMO.dbo",
            "BOM",
            "",
            [
                ("PARENT_MATERIAL", "STRING", ""),
                ("COMPONENT_MATERIAL", "STRING", ""),
                ("QTY_PER", "DECIMAL(18,6)", ""),
                ("EFF_FROM", "DATE", ""),
                ("EFF_TO", "DATE", ""),
                ("IS_ACTIVE", "BOOLEAN", ""),
                ("LOADED_AT", "TIMESTAMP", ""),
            ],
            pa.table(
                {
                    "PARENT_MATERIAL": pa.array(["M-1001", "M-1001", "M-2001"]),
                    "COMPONENT_MATERIAL": pa.array(["API-77", "EXC-03", "API-77"]),
                    "QTY_PER": pa.array(
                        [Decimal("0.010000"), Decimal("1.250000"), Decimal("0.020000")],
                        pa.decimal128(18, 6),
                    ),
                    "EFF_FROM": pa.array([date(2019, 1, 1)] * 3),
                    "EFF_TO": pa.array(
                        [date(9999, 12, 31), date(2024, 12, 31), date(9999, 12, 31)]
                    ),
                    "IS_ACTIVE": pa.array([True, False, True]),
                    "LOADED_AT": pa.array([_ts(2026, 9, 30, 2, 15, 0)] * 3, utc_us),
                }
            ),
        ),
    ]


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_fixture(root: Path, tables: Sequence[FixtureTable] | None = None) -> Path:
    """Write parquet, one knowledge file and a manifest in the pinned format."""
    data_dir = root / "data"
    entries = []
    for table in tables if tables is not None else default_tables():
        path = data_dir / table.rel_path
        path.parent.mkdir(parents=True, exist_ok=True)
        pq.write_table(table.data, path)
        entries.append(
            {
                "platform": table.platform,
                "namespace": table.namespace,
                "name": table.name,
                "path": table.rel_path,
                "row_count": table.data.num_rows,
                "content_hash": _sha256(path),
                "comment": table.comment,
                "columns": [
                    {"name": name, "type": sql_type, "comment": comment}
                    for name, sql_type, comment in table.columns
                ],
            }
        )
    knowledge_path = data_dir / "knowledge" / "lead_times.json"
    knowledge_path.parent.mkdir(parents=True, exist_ok=True)
    knowledge_path.write_text(json.dumps({"API-77": {"lead_time_days": 120}}))
    knowledge = [
        {
            "name": "lead_times",
            "path": "knowledge/lead_times.json",
            "content_hash": _sha256(knowledge_path),
        }
    ]
    body = {"tables": entries, "knowledge": knowledge}
    manifest_hash = hashlib.sha256(
        json.dumps(body, sort_keys=True).encode()
    ).hexdigest()
    manifest = {
        "seed": 42,
        "as_of": "2026-09-30",
        "manifest_hash": manifest_hash,
        **body,
    }
    manifest_path = data_dir / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2))
    return manifest_path


# Fakes


class FakeVolume:
    """The Databricks Files API, writing into a local folder."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.uploads: list[tuple[str, bool]] = []

    def local(self, file_path: str) -> str:
        assert file_path.startswith("/Volumes/"), file_path
        return str(self.root / file_path.removeprefix("/Volumes/"))

    def upload(self, file_path: str, contents: BinaryIO, *, overwrite: bool) -> None:
        target = Path(self.local(file_path))
        if target.exists() and not overwrite:
            raise FileExistsError(file_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(contents.read())
        self.uploads.append((file_path, overwrite))


def lakehouse_load(lakehouse_db: Path, schema: str, table: str, parquet: Path) -> None:
    """What a Lakehouse load does here: replace the table, types from the parquet."""
    with duckdb.connect(str(lakehouse_db)) as connection:
        connection.execute(f'CREATE SCHEMA IF NOT EXISTS "{schema}"')
        connection.execute(
            f'CREATE OR REPLACE TABLE "{schema}"."{table}" AS '
            f"SELECT * FROM read_parquet('{parquet}')"
        )


class FakeFab:
    """The ``fab`` CLI: ``cp`` into a fake OneLake folder and ``table load``."""

    def __init__(self, onelake: Path, lakehouse_db: Path, workspace: str) -> None:
        self.onelake = onelake
        self.lakehouse_db = lakehouse_db
        self.workspace = workspace
        self.calls: list[list[str]] = []
        self.fail_on: str | None = None

    def _local(self, remote: str) -> Path:
        prefix = f"{self.workspace}.Workspace/{self.lakehouse_db.stem}.Lakehouse/"
        assert remote.startswith(prefix), remote
        return self.onelake / remote.removeprefix(prefix)

    def run(self, args: Sequence[str]) -> CommandResult:
        args = list(args)
        self.calls.append(args)
        if self.fail_on and self.fail_on in args:
            return CommandResult(1, "", "x [NotFound] table load failed")
        match args:
            case ["fab", "cp", source, target, "-f"]:
                local = self._local(target)
                local.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source, local)
            case [
                "fab",
                "table",
                "load",
                target,
                "--file",
                remote,
                "--mode",
                "overwrite",
                "--format",
                "format=parquet",
            ]:
                tables_dir, schema, table = (
                    self._local(target).relative_to(self.onelake).parts
                )
                assert tables_dir == "Tables"
                lakehouse_load(self.lakehouse_db, schema, table, self._local(remote))
            case _:
                return CommandResult(2, "", f"unexpected command {args}")
        return CommandResult(0, "ok", "")


@dataclass
class FakeOneLakeHttp:
    """The OneLake DFS API and the Load Table API, over local files."""

    onelake: Path
    lakehouse_db: Path
    running_polls: int = 1
    fail_loads: bool = False
    refresh_failures: list[str] = field(default_factory=list)
    requests: list[tuple[str, str]] = field(default_factory=list)
    workspace_metadata: dict[str, str] = field(
        default_factory=lambda: {"id": WORKSPACE_ID, "displayName": WORKSPACE}
    )
    lakehouse_metadata: dict[str, str] = field(
        default_factory=lambda: {
            "id": LAKEHOUSE_ID,
            "displayName": "SUPPLY_DEMO",
            "workspaceId": WORKSPACE_ID,
        }
    )
    _pending: dict[str, bytearray] = field(default_factory=dict)
    _operations: dict[str, dict[str, Any]] = field(default_factory=dict)

    def request(
        self, method: str, url: str, headers: dict[str, str], body: bytes | None = None
    ) -> HttpResponse:
        self.requests.append((method, url))
        assert headers["Authorization"].startswith("Bearer ")
        parsed = urlparse(url)
        query = dict(part.split("=", 1) for part in parsed.query.split("&") if part)
        if parsed.netloc == "onelake.dfs.fabric.microsoft.com":
            return self._dfs(method, unquote(parsed.path), query, body or b"")
        if method == "POST" and parsed.path.endswith("/load"):
            return self._start_load(parsed.path, json.loads(body or b"{}"))
        if method == "GET" and parsed.path == f"/v1/workspaces/{WORKSPACE_ID}":
            return HttpResponse(200, {}, json.dumps(self.workspace_metadata).encode())
        if method == "GET" and parsed.path == LAKEHOUSE_PATH:
            payload = {
                **self.lakehouse_metadata,
                "properties": {"sqlEndpointProperties": {"id": "sql-1"}},
            }
            return HttpResponse(200, {}, json.dumps(payload).encode())
        if method == "POST" and parsed.path == REFRESH_PATH:
            return self._start_refresh()
        if method == "GET" and parsed.path.endswith("/result"):
            return self._refresh_result(parsed.path.split("/")[-2])
        if method == "GET" and parsed.path.startswith("/v1/operations/"):
            return self._poll(parsed.path.rsplit("/", 1)[1])
        return HttpResponse(404, {}, b'{"errorCode":"NotFound"}')

    def _dfs(
        self, method: str, path: str, query: dict[str, str], body: bytes
    ) -> HttpResponse:
        _, workspace, lakehouse, relative = path.split("/", 3)
        if (workspace, lakehouse) != (WORKSPACE_ID, LAKEHOUSE_ID):
            return HttpResponse(404, {}, b'{"error":"ArtifactNotFound"}')
        if method == "PUT" and query.get("resource") == "file":
            self._pending[relative] = bytearray()
            return HttpResponse(201)
        buffer = self._pending.get(relative)
        if buffer is None:
            return HttpResponse(404)
        position = int(query["position"])
        if query.get("action") == "append" and position == len(buffer):
            buffer.extend(body)
            return HttpResponse(202)
        if query.get("action") == "flush" and position == len(buffer):
            target = self.onelake / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(bytes(buffer))
            return HttpResponse(200)
        return HttpResponse(400, {}, b'{"error":"InvalidFlushPosition"}')

    def _start_load(self, path: str, body: dict[str, Any]) -> HttpResponse:
        parts = path.split("/")
        schema, table = (
            parts[parts.index("schemas") + 1],
            parts[parts.index("tables") + 1],
        )
        assert body["mode"] == "Overwrite"
        assert body["formatOptions"] == {"format": "Parquet"}
        operation = f"op-{len(self._operations)}"
        self._operations[operation] = {
            "schema": schema,
            "table": table,
            "file": self.onelake / body["relativePath"],
            "polls": 0,
        }
        return HttpResponse(
            202,
            {
                "location": f"https://api.fabric.microsoft.com/v1/operations/{operation}",
                "retry-after": "2",
            },
        )

    def _start_refresh(self) -> HttpResponse:
        operation = f"op-{len(self._operations)}"
        self._operations[operation] = {"refresh": True, "polls": 0}
        return HttpResponse(
            202,
            {
                "location": f"https://api.fabric.microsoft.com/v1/operations/{operation}",
                "retry-after": "2",
            },
        )

    def _refresh_result(self, operation: str) -> HttpResponse:
        assert self._operations[operation].get("done")
        tables = [
            {"tableName": name, "status": "Failure"} for name in self.refresh_failures
        ] + [{"tableName": "MATERIAL_NDC_XREF", "status": "Success"}]
        return HttpResponse(200, {}, json.dumps({"value": tables}).encode())

    def _poll(self, operation: str) -> HttpResponse:
        state = self._operations[operation]
        state["polls"] += 1
        if state["polls"] <= self.running_polls:
            return HttpResponse(200, {}, b'{"status":"Running"}')
        if state.get("refresh"):
            state["done"] = True
            return HttpResponse(200, {}, b'{"status":"Succeeded"}')
        if self.fail_loads or not state["file"].is_file():
            return HttpResponse(
                200, {}, b'{"status":"Failed","error":{"errorCode":"PathNotFound"}}'
            )
        lakehouse_load(
            self.lakehouse_db, state["schema"], state["table"], state["file"]
        )
        return HttpResponse(200, {}, b'{"status":"Succeeded"}')


_CATALOG_METADATA = re.compile(
    r"information_schema|duckdb_columns|duckdb_tables", re.IGNORECASE
)
_SHOW_TABLES = re.compile(r'^SHOW TABLES IN "([^"]+)"\."([^"]+)"$', re.IGNORECASE)
_DESCRIBE = re.compile(
    r'^DESCRIBE TABLE "([^"]+)"\."([^"]+)"\."([^"]+)"$', re.IGNORECASE
)
_GOVERNANCE_VIEW = re.compile(
    r'^SELECT \* FROM "([^"]+)"\.information_schema\.(row_filters|column_masks)$',
    re.IGNORECASE,
)


@dataclass
class FakeGovernance:
    """What Unity Catalog's information_schema lists as governed.

    The rows are (catalog, schema, table) for row filters and (catalog, schema,
    table, column) for column masks. The fake does not apply them: a test
    changes the data to what the governed view would return.
    """

    row_filters: list[tuple[str, str, str]] = field(default_factory=list)
    column_masks: list[tuple[str, str, str, str]] = field(default_factory=list)


class FakeDatabricksEngine:
    """The Databricks stand-in's catalog metadata, on top of DuckDB.

    - The ``supply_demo`` foreign catalog has no information_schema, like a
      OneLake foreign catalog. Any catalog metadata query on it fails, even
      though DuckDB itself could answer it. Only SHOW TABLES and DESCRIBE TABLE
      work, with Databricks' row shapes and lower-case table names.
    - ``<catalog>.information_schema.row_filters`` and ``column_masks`` answer
      from ``governance`` when it is set. Otherwise they reach DuckDB, which
      has no such views, so the lookup fails as it would without permission.
    """

    def __init__(self, inner: DuckDbEngine, governance: FakeGovernance | None) -> None:
        self._inner = inner
        self._governance = governance
        self.statements: list[str] = []

    @property
    def dialect(self) -> Dialect:
        return self._inner.dialect

    def query(self, sql: str) -> list[Row]:
        self.statements.append(sql)
        statement = sql.strip()
        if match := _SHOW_TABLES.match(statement):
            return self._show_tables(*match.groups())
        if match := _DESCRIBE.match(statement):
            return self._describe(*match.groups())
        if (match := _GOVERNANCE_VIEW.match(statement)) and self._governance:
            return self._governance_rows(*match.groups())
        if FEDERATED_CATALOG in sql.lower() and _CATALOG_METADATA.search(sql):
            raise EngineError(
                "databricks: [TABLE_OR_VIEW_NOT_FOUND] The table or view "
                f"{FEDERATED_CATALOG}.information_schema.columns cannot be found"
            )
        return self._inner.query(sql)

    def execute(self, sql: str) -> None:
        self._inner.execute(sql)

    def _where(self, catalog: str, schema: str) -> str:
        literal = self.dialect.literal
        return (
            f"WHERE lower(database_name) = lower({literal(catalog)}) "
            f"AND lower(schema_name) = lower({literal(schema)})"
        )

    def _show_tables(self, catalog: str, schema: str) -> list[Row]:
        rows = self._inner.query(
            f"SELECT table_name FROM duckdb_tables() {self._where(catalog, schema)}"
        )
        return [(schema.lower(), str(row[0]).lower(), False) for row in rows]

    def _describe(self, catalog: str, schema: str, table: str) -> list[Row]:
        rows = self._inner.query(
            "SELECT column_name, data_type, comment FROM duckdb_columns() "
            f"{self._where(catalog, schema)} "
            f"AND lower(table_name) = lower({self.dialect.literal(table)}) "
            "ORDER BY column_index"
        )
        if not rows:
            raise EngineError(
                "databricks: [TABLE_OR_VIEW_NOT_FOUND] The table or view "
                f"{catalog}.{schema}.{table} cannot be found"
            )
        # Databricks follows the columns with metadata sections. The partition
        # section repeats a column name, so a parser that reads past the blank
        # row counts that column twice.
        return [
            *rows,
            ("", "", ""),
            ("# Partition Information", "", ""),
            ("# col_name", "data_type", "comment"),
            (rows[0][0], rows[0][1], None),
        ]

    def _governance_rows(self, catalog: str, view: str) -> list[Row]:
        assert self._governance is not None
        listed: list[tuple[str, ...]] = (
            list(self._governance.row_filters)
            if view.lower() == "row_filters"
            else list(self._governance.column_masks)
        )
        # The rows lead with the columns verify reads, then the function name.
        return [
            (*row, f"{catalog}.governance.fn")
            for row in listed
            if row[0].lower() == catalog.lower()
        ]


class FakeTokens:
    def __init__(self) -> None:
        self.scopes: list[str] = []

    def token(self, scope: str) -> str:
        self.scopes.append(scope)
        return "fake-token"


@dataclass
class LocalPlatforms:
    """Both platforms on local DuckDB files, plus their fakes."""

    root: Path
    manifest_path: Path
    volume: FakeVolume
    fab: FakeFab
    http: FakeOneLakeHttp
    tokens: FakeTokens
    sleeps: list[float] = field(default_factory=list)
    governance: FakeGovernance | None = None
    engines: list[FakeDatabricksEngine] = field(default_factory=list)

    @property
    def dbx_db(self) -> Path:
        return self.root / "pharma_demo.duckdb"

    @property
    def fabric_db(self) -> Path:
        return self.root / "SUPPLY_DEMO.duckdb"

    @property
    def foreign_db(self) -> Path:
        """The file the foreign catalog reads. Tests may point it at a copy."""
        override = self.root / "foreign.duckdb"
        return override if override.exists() else self.fabric_db

    def dialect(self) -> DuckDbDialect:
        return DuckDbDialect(path_resolver=self.volume.local)

    def set_governance(
        self,
        row_filters: Sequence[tuple[str, str, str]] = (),
        column_masks: Sequence[tuple[str, str, str, str]] = (),
    ) -> None:
        """List row filters and masks in the fake Databricks information_schema."""
        self.governance = FakeGovernance(list(row_filters), list(column_masks))

    @contextmanager
    def databricks_engine(
        self, *, foreign: bool = True
    ) -> Iterator[FakeDatabricksEngine]:
        with duckdb.connect(str(self.dbx_db)) as connection:
            if foreign and self.foreign_db.exists():
                connection.execute(
                    f"ATTACH '{self.foreign_db}' AS {FEDERATED_CATALOG} (READ_ONLY)"
                )
            engine = FakeDatabricksEngine(
                DuckDbEngine(connection, self.dialect()), self.governance
            )
            self.engines.append(engine)
            yield engine

    @contextmanager
    def fabric_engine(self, database: str = "SUPPLY_DEMO") -> Iterator[DuckDbEngine]:
        assert database == self.fabric_db.stem
        with duckdb.connect(str(self.fabric_db), read_only=True) as connection:
            yield DuckDbEngine(connection)

    def fab_loader(self) -> FabCliLoader:
        return FabCliLoader(self.fab, WORKSPACE)

    def api_loader(self) -> OneLakeApiLoader:
        return OneLakeApiLoader(
            self.http,
            self.tokens,
            WORKSPACE_ID,
            LAKEHOUSE_ID,
            sleep=self.sleeps.append,
        )

    def clients(self) -> Clients:
        def fabric_loader(method: str) -> FabricLoader:
            return self.fab_loader() if method == "fab" else self.api_loader()

        return Clients(
            databricks_engine=self.databricks_engine,
            fabric_engine=self.fabric_engine,
            volume_files=lambda: self.volume,
            staging_volume=lambda: VOLUME,
            fabric_loader=fabric_loader,
        )

    def run_sql(self, db: Path, *statements: str) -> None:
        """Tamper with a platform after a load, to prove verify notices."""
        with duckdb.connect(str(db)) as connection:
            for statement in statements:
                connection.execute(statement)


@pytest.fixture
def fixture_tables() -> list[FixtureTable]:
    return default_tables()


@pytest.fixture
def make_platforms(tmp_path: Path) -> Callable[..., LocalPlatforms]:
    def make(tables: Sequence[FixtureTable] | None = None) -> LocalPlatforms:
        manifest_path = write_fixture(tmp_path, tables)
        onelake = tmp_path / "onelake"
        lakehouse_db = tmp_path / "SUPPLY_DEMO.duckdb"
        return LocalPlatforms(
            root=tmp_path,
            manifest_path=manifest_path,
            volume=FakeVolume(tmp_path / "volumes"),
            fab=FakeFab(onelake, lakehouse_db, WORKSPACE),
            http=FakeOneLakeHttp(onelake, lakehouse_db),
            tokens=FakeTokens(),
        )

    return make


@pytest.fixture
def platforms(make_platforms: Callable[..., LocalPlatforms]) -> LocalPlatforms:
    return make_platforms()
