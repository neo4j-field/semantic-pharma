"""Load every ``SUPPLY_DEMO.dbo`` table into the Fabric Lakehouse.

Two loaders sit behind one interface:

- ``FabCliLoader`` copies each parquet file to the Lakehouse ``Files`` area
  with ``fab cp`` and loads it with ``fab table load``. ``fab`` is an external
  CLI run through subprocess.
- ``OneLakeApiLoader`` is the fallback. It uploads with the OneLake DFS API
  through ``onelake`` and loads with the Lakehouse Load Table API for
  schema-enabled lakehouses through ``fabric_items``.

Both overwrite the staged file and load in overwrite mode, so they are
idempotent. The Lakehouse takes column types from the parquet file, so both
first check that the parquet types map to the manifest types. Neither can set
table or column comments, so manifest comments on Fabric tables are reported
as warnings instead.
"""

from __future__ import annotations

import logging
import subprocess
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol
from urllib.parse import quote

from pharma_load.azure_auth import AzureAuth
from pharma_load.fabric_api import FABRIC_API, FabricApiError, FabricClient, Pacing
from pharma_load.fabric_items import FabricItems, Lakehouse, TableSyncStatus
from pharma_load.manifest import Manifest, TableSpec
from pharma_load.onelake import ONELAKE_DFS, OneLake
from pharma_load.report import LoadError, LoadReport, precheck_parquet
from pharma_semantic.shared.tool_contract import Platform
from pharma_settings.resources import DEFAULT_NAMES

log = logging.getLogger(__name__)

STAGING_FOLDER = "staging"


class FabricLoader(Protocol):
    def load(self, manifest: Manifest) -> LoadReport: ...


def staged_file(table: TableSpec) -> str:
    """The table's staged parquet path, relative to the Lakehouse root."""
    return f"Files/{STAGING_FOLDER}/{table.rel_path.lstrip('/')}"


def _new_report(manifest: Manifest, method: str, tables: list[TableSpec]) -> LoadReport:
    report = LoadReport(
        platform=Platform.FABRIC.value,
        manifest_hash=manifest.manifest_hash,
        method=method,
    )
    for table in tables:
        if table.comment or any(column.comment for column in table.columns):
            report.warnings.append(
                f"{table.qualified_name}: the Lakehouse cannot store comments, "
                "so the manifest comments were not applied"
            )
    return report


# fab CLI loader


@dataclass(frozen=True)
class CommandResult:
    returncode: int
    stdout: str
    stderr: str


class CommandRunner(Protocol):
    def run(self, args: Sequence[str]) -> CommandResult: ...


class SubprocessRunner:
    """Runs a command with no shell and captures its output."""

    def __init__(self, timeout_s: float = 1800) -> None:
        self._timeout_s = timeout_s

    def run(self, args: Sequence[str]) -> CommandResult:
        try:
            done = subprocess.run(
                list(args),
                capture_output=True,
                text=True,
                check=False,
                timeout=self._timeout_s,
            )
        except (OSError, subprocess.TimeoutExpired) as err:
            raise LoadError(f"cannot run {args[0]}: {err}") from err
        return CommandResult(done.returncode, done.stdout, done.stderr)


class FabCliLoader:
    def __init__(self, runner: CommandRunner, workspace: str, fab: str = "fab") -> None:
        self._runner = runner
        self._workspace = workspace
        self._fab = fab

    def lakehouse_path(self, table: TableSpec) -> str:
        return f"{self._workspace}.Workspace/{table.catalog}.Lakehouse"

    def commands(self, table: TableSpec) -> list[list[str]]:
        """The two ``fab`` commands that stage and load one table."""
        root = self.lakehouse_path(table)
        remote_file = f"{root}/{staged_file(table)}"
        return [
            [self._fab, "cp", str(table.path), remote_file, "-f"],
            [
                self._fab,
                "table",
                "load",
                f"{root}/Tables/{table.schema}/{table.name}",
                "--file",
                remote_file,
                "--mode",
                "overwrite",
                "--format",
                "format=parquet",
            ],
        ]

    def load(self, manifest: Manifest) -> LoadReport:
        tables = manifest.for_platform(Platform.FABRIC)
        precheck_parquet(tables)
        report = _new_report(manifest, "fab-cli", tables)
        for table in tables:
            for command in self.commands(table):
                log.info("running %s", " ".join(command))
                result = self._runner.run(command)
                if result.returncode != 0:
                    raise LoadError(
                        f"{table.qualified_name}: {' '.join(command[:3])} failed "
                        f"with exit code {result.returncode}: "
                        f"{result.stderr.strip() or result.stdout.strip()}"
                    )
            report.tables.append(table.qualified_name)
        return report


# OneLake DFS plus Load Table API fallback

# These keys hold ids, which Fabric may return in another case.
_ID_KEYS = frozenset({"id", "workspaceId"})


@contextmanager
def _step(what: str) -> Iterator[None]:
    """Name the step in a Fabric error, keeping its type, status and error code."""
    try:
        yield
    except FabricApiError as error:
        raise type(error)(
            f"{what} failed: {error}", status=error.status, error_code=error.error_code
        ) from error


def _check(what: str, *fields: tuple[str, str, str]) -> None:
    """Raise on the first ``(key, expected, actual)`` field that differs."""
    for key, expected, actual in fields:
        if key in _ID_KEYS:
            matches = actual.lower() == expected.lower()
        else:
            matches = actual == expected
        if not matches:
            raise LoadError(f"{what}: expected {key} {expected!r}, got {actual!r}")


class OneLakeApiLoader:
    """Upload through ``OneLake`` and load, verify and refresh through ``FabricItems``.

    Building one sends nothing. Each loader builds its own clients over
    ``auth``. An injected transport is shared and never closed.
    """

    def __init__(
        self,
        auth: AzureAuth,
        workspace_id: str,
        lakehouse_id: str,
        *,
        workspace_name: str | None = None,
        lakehouse_name: str | None = None,
        pacing: Pacing | None = None,
    ) -> None:
        self._items = FabricItems(FabricClient(auth, pacing))
        self._onelake = OneLake(auth, workspace_id, lakehouse_id)
        self._workspace_id = workspace_id
        self._lakehouse_id = lakehouse_id
        self._workspace_name = workspace_name
        self._lakehouse_name = lakehouse_name

    def verify_target(
        self,
        workspace_name: str | None,
        lakehouse_name: str,
        *,
        sql_endpoint: str | None = None,
    ) -> None:
        """Verify the named Fabric target and, when needed, its SQL endpoint."""
        if self._lakehouse_name and lakehouse_name != self._lakehouse_name:
            raise LoadError(
                f"FABRIC_LAKEHOUSE_NAME {self._lakehouse_name!r} does not match "
                f"manifest Lakehouse {lakehouse_name!r}"
            )
        if not workspace_name:
            if lakehouse_name == DEFAULT_NAMES.lakehouse and sql_endpoint is None:
                return
            raise LoadError(
                "FABRIC_WORKSPACE_NAME is required to verify a renamed Fabric target"
            )

        what = "Get Fabric workspace for FABRIC_WORKSPACE_ID"
        with _step(what):
            workspace = self._items.get_workspace(self._workspace_id)
        _check(
            what,
            ("id", self._workspace_id, workspace.id),
            ("displayName", workspace_name, workspace.display_name),
        )
        what = "Get Fabric Lakehouse for FABRIC_LAKEHOUSE_ID"
        lakehouse = self._lakehouse(what)
        _check(
            what,
            ("id", self._lakehouse_id, lakehouse.id),
            ("workspaceId", self._workspace_id, lakehouse.workspace_id),
            ("displayName", lakehouse_name, lakehouse.display_name),
        )

        if sql_endpoint is not None:
            endpoint = lakehouse.properties.sql_endpoint_properties
            actual = endpoint.connection_string if endpoint else None
            if not actual or not actual.strip():
                raise LoadError(
                    "Cannot verify FABRIC_SQL_ENDPOINT. "
                    "The Lakehouse returned no SQL endpoint."
                )
            if (
                actual.strip().rstrip(".").casefold()
                != sql_endpoint.strip().rstrip(".").casefold()
            ):
                raise LoadError(
                    "FABRIC_SQL_ENDPOINT does not match the SQL endpoint of "
                    f"Lakehouse {lakehouse_name!r}."
                )

    def _lakehouse(self, what: str) -> Lakehouse:
        with _step(what):
            return self._items.get_lakehouse(self._workspace_id, self._lakehouse_id)

    # The URL helpers stay for the dry-run labels until changes C and G.
    def file_url(self, relative_path: str) -> str:
        return (
            f"{ONELAKE_DFS}/{self._workspace_id}/{self._lakehouse_id}/"
            f"{quote(relative_path)}"
        )

    def load_url(self, table: TableSpec) -> str:
        return (
            f"{FABRIC_API}/workspaces/{self._workspace_id}/lakehouses/"
            f"{self._lakehouse_id}/schemas/{quote(table.schema)}/tables/"
            f"{quote(table.name)}/load?beta=True"
        )

    def upload(self, local: Path, relative_path: str) -> None:
        """Create or overwrite one file. The storage SDK sends it in chunks."""
        self._onelake.upload(relative_path, local.read_bytes())

    def load_table(self, table: TableSpec, relative_path: str) -> None:
        """Start a Load Table operation and wait for it to finish."""
        with _step(f"Load Table {table.qualified_name}"):
            self._items.load_table(
                self._workspace_id,
                self._lakehouse_id,
                table.schema,
                table.name,
                relative_path,
            )

    # The URL helpers stay for the dry-run labels until changes C and G.
    def lakehouse_url(self) -> str:
        return (
            f"{FABRIC_API}/workspaces/{self._workspace_id}/lakehouses/"
            f"{self._lakehouse_id}"
        )

    def refresh_url(self, sql_endpoint_id: str) -> str:
        return (
            f"{FABRIC_API}/workspaces/{self._workspace_id}/sqlEndpoints/"
            f"{quote(sql_endpoint_id)}/refreshMetadata"
        )

    def sql_endpoint_id(self) -> str:
        """The id of the Lakehouse's SQL analytics endpoint."""
        endpoint = self._lakehouse("Get Lakehouse").properties.sql_endpoint_properties
        if endpoint is None or not endpoint.id:
            raise LoadError("Get Lakehouse returned no sqlEndpointProperties.id")
        return endpoint.id

    def refresh_metadata(self) -> list[TableSyncStatus]:
        """Sync the SQL analytics endpoint with the Lakehouse tables.

        A loaded table can take minutes to show on the endpoint without this.
        Returns one status per table. Raises if any table failed to sync, or
        if the result has no list of statuses.
        """
        endpoint_id = self.sql_endpoint_id()
        with _step("Refresh SQL endpoint metadata"):
            return self._items.refresh_sql_endpoint(self._workspace_id, endpoint_id)

    def load(self, manifest: Manifest) -> LoadReport:
        tables = manifest.for_platform(Platform.FABRIC)
        precheck_parquet(tables)
        catalogs = {table.catalog for table in tables}
        if len(catalogs) > 1:
            raise LoadError(f"expected one Fabric Lakehouse, found {sorted(catalogs)}")
        lakehouse_name = next(
            iter(catalogs), self._lakehouse_name or DEFAULT_NAMES.lakehouse
        )
        self.verify_target(self._workspace_name, lakehouse_name)
        report = _new_report(manifest, "onelake-api", tables)
        for table in tables:
            relative_path = staged_file(table)
            log.info("uploading %s to %s", table.qualified_name, relative_path)
            self.upload(table.path, relative_path)
            self.load_table(table, relative_path)
            report.tables.append(table.qualified_name)
        synced = self.refresh_metadata()
        log.info("refreshed the SQL endpoint metadata for %d tables", len(synced))
        return report
