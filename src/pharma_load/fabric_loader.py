"""Load every ``SUPPLY_DEMO.dbo`` table into the Fabric Lakehouse.

Two loaders sit behind one interface:

- ``FabCliLoader`` copies each parquet file to the Lakehouse ``Files`` area
  with ``fab cp`` and loads it with ``fab table load``. ``fab`` is an external
  CLI run through subprocess.
- ``OneLakeApiLoader`` is the fallback. It uploads with the OneLake DFS API and
  loads with the Lakehouse Load Table API for schema-enabled lakehouses, using
  plain HTTPS and ``azure-identity`` tokens.

Both overwrite the staged file and load in overwrite mode, so they are
idempotent. The Lakehouse takes column types from the parquet file, so both
first check that the parquet types map to the manifest types. Neither can set
table or column comments, so manifest comments on Fabric tables are reported
as warnings instead.
"""

from __future__ import annotations

import json
import logging
import subprocess
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol
from urllib.parse import quote

from pharma_load.manifest import Manifest, TableSpec
from pharma_load.report import LoadError, LoadReport, precheck_parquet
from pharma_semantic.shared.tool_contract import Platform
from pharma_settings.resources import DEFAULT_NAMES

log = logging.getLogger(__name__)

STAGING_FOLDER = "staging"
ONELAKE_DFS = "https://onelake.dfs.fabric.microsoft.com"
FABRIC_API = "https://api.fabric.microsoft.com/v1"
STORAGE_SCOPE = "https://storage.azure.com/.default"
FABRIC_SCOPE = "https://api.fabric.microsoft.com/.default"
DFS_API_VERSION = "2023-11-03"
UPLOAD_CHUNK_BYTES = 8 * 1024 * 1024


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


@dataclass(frozen=True)
class HttpResponse:
    status: int
    headers: dict[str, str] = field(default_factory=dict)
    body: bytes = b""

    def json(self) -> dict[str, object]:
        return json.loads(self.body) if self.body else {}


class HttpClient(Protocol):
    def request(
        self, method: str, url: str, headers: dict[str, str], body: bytes | None = None
    ) -> HttpResponse: ...


class UrllibHttpClient:
    """``HttpClient`` over the standard library, so no new dependency."""

    def __init__(self, timeout_s: float = 300) -> None:
        self._timeout_s = timeout_s

    def request(
        self, method: str, url: str, headers: dict[str, str], body: bytes | None = None
    ) -> HttpResponse:
        request = urllib.request.Request(url, data=body, headers=headers, method=method)
        try:
            with urllib.request.urlopen(request, timeout=self._timeout_s) as response:
                return HttpResponse(
                    response.status,
                    {k.lower(): v for k, v in response.headers.items()},
                    response.read(),
                )
        except urllib.error.HTTPError as err:
            return HttpResponse(
                err.code, {k.lower(): v for k, v in err.headers.items()}, err.read()
            )
        except urllib.error.URLError as err:
            raise LoadError(f"{method} {url} failed: {err.reason}") from err


class TokenSource(Protocol):
    def token(self, scope: str) -> str: ...


class AzureTokenSource:
    """Entra tokens from ``DefaultAzureCredential``."""

    def __init__(self) -> None:
        from azure.identity import DefaultAzureCredential

        self._credential = DefaultAzureCredential()

    def token(self, scope: str) -> str:
        return self._credential.get_token(scope).token


def _expect(response: HttpResponse, allowed: tuple[int, ...], what: str) -> None:
    if response.status not in allowed:
        detail = response.body.decode(errors="replace")[:500]
        raise LoadError(f"{what} returned HTTP {response.status}: {detail}")


def _sql_endpoint_properties(metadata: dict[str, object]) -> dict[str, object]:
    properties = metadata.get("properties")
    endpoint = (
        properties.get("sqlEndpointProperties")
        if isinstance(properties, dict)
        else None
    )
    return endpoint if isinstance(endpoint, dict) else {}


class OneLakeApiLoader:
    def __init__(
        self,
        http: HttpClient,
        tokens: TokenSource,
        workspace_id: str,
        lakehouse_id: str,
        *,
        workspace_name: str | None = None,
        lakehouse_name: str | None = None,
        poll_timeout_s: float = 1800,
        default_poll_s: float = 5,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._http = http
        self._tokens = tokens
        self._workspace_id = workspace_id
        self._lakehouse_id = lakehouse_id
        self._workspace_name = workspace_name
        self._lakehouse_name = lakehouse_name
        self._poll_timeout_s = poll_timeout_s
        self._default_poll_s = default_poll_s
        self._sleep = sleep
        self._clock = clock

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

        headers = {"Authorization": f"Bearer {self._tokens.token(FABRIC_SCOPE)}"}
        self._verify_metadata(
            f"{FABRIC_API}/workspaces/{self._workspace_id}",
            "Get Fabric workspace for FABRIC_WORKSPACE_ID",
            headers,
            {"id": self._workspace_id, "displayName": workspace_name},
        )
        metadata = self._verify_metadata(
            self.lakehouse_url(),
            "Get Fabric Lakehouse for FABRIC_LAKEHOUSE_ID",
            headers,
            {
                "id": self._lakehouse_id,
                "workspaceId": self._workspace_id,
                "displayName": lakehouse_name,
            },
        )

        if sql_endpoint is not None:
            actual = _sql_endpoint_properties(metadata).get("connectionString")
            if not isinstance(actual, str) or not actual.strip():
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

    def _verify_metadata(
        self, url: str, what: str, headers: dict[str, str], expected: dict[str, str]
    ) -> dict[str, object]:
        response = self._http.request("GET", url, headers)
        _expect(response, (200,), what)
        try:
            metadata = response.json()
        except (json.JSONDecodeError, UnicodeDecodeError) as err:
            raise LoadError(f"{what} returned invalid JSON") from err
        if not isinstance(metadata, dict):
            raise LoadError(f"{what} returned invalid metadata")

        for key, value in expected.items():
            actual = metadata.get(key)
            if key in ("id", "workspaceId") and isinstance(actual, str):
                matches = actual.lower() == value.lower()
            else:
                matches = actual == value
            if not matches:
                raise LoadError(f"{what}: expected {key} {value!r}, got {actual!r}")
        return metadata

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
        """Create or overwrite one file with the DFS create, append, flush calls."""
        url = self.file_url(relative_path)
        headers = {
            "Authorization": f"Bearer {self._tokens.token(STORAGE_SCOPE)}",
            "x-ms-version": DFS_API_VERSION,
        }
        response = self._http.request("PUT", f"{url}?resource=file", headers, b"")
        _expect(response, (200, 201), f"OneLake create {relative_path}")
        position = 0
        with local.open("rb") as handle:
            while chunk := handle.read(UPLOAD_CHUNK_BYTES):
                response = self._http.request(
                    "PATCH", f"{url}?action=append&position={position}", headers, chunk
                )
                _expect(response, (200, 202), f"OneLake append {relative_path}")
                position += len(chunk)
        response = self._http.request(
            "PATCH", f"{url}?action=flush&position={position}", headers, b""
        )
        _expect(response, (200,), f"OneLake flush {relative_path}")

    def load_table(self, table: TableSpec, relative_path: str) -> None:
        """Start a Load Table operation and wait for it to finish."""
        headers = {
            "Authorization": f"Bearer {self._tokens.token(FABRIC_SCOPE)}",
            "Content-Type": "application/json",
        }
        body = {
            "relativePath": relative_path,
            "pathType": "File",
            "mode": "Overwrite",
            "recursive": False,
            "formatOptions": {"format": "Parquet"},
        }
        response = self._http.request(
            "POST", self.load_url(table), headers, json.dumps(body).encode()
        )
        what = f"Load Table {table.qualified_name}"
        _expect(response, (200, 202), what)
        if response.status == 202:
            self._wait(response, headers, what)

    def _wait(self, response: HttpResponse, headers: dict[str, str], what: str) -> str:
        """Poll a long running operation until it succeeds. Returns its URL."""
        location = response.headers.get("location")
        if not location:
            raise LoadError(f"{what}: no Location header")
        deadline = self._clock() + self._poll_timeout_s
        while True:
            wait = float(response.headers.get("retry-after", self._default_poll_s))
            self._sleep(wait)
            response = self._http.request("GET", location, headers)
            _expect(response, (200,), f"{what} status")
            status = str(response.json().get("status", ""))
            if status == "Succeeded":
                return location
            if status == "Failed":
                raise LoadError(f"{what} failed: {response.json().get('error')}")
            if self._clock() > deadline:
                raise LoadError(f"{what} timed out")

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
        headers = {"Authorization": f"Bearer {self._tokens.token(FABRIC_SCOPE)}"}
        response = self._http.request("GET", self.lakehouse_url(), headers)
        _expect(response, (200,), "Get Lakehouse")
        endpoint_id = _sql_endpoint_properties(response.json()).get("id")
        if not endpoint_id:
            raise LoadError("Get Lakehouse returned no sqlEndpointProperties.id")
        return str(endpoint_id)

    def refresh_metadata(self) -> list[dict[str, object]]:
        """Sync the SQL analytics endpoint with the Lakehouse tables.

        A loaded table can take minutes to show on the endpoint without this.
        Returns one status entry per table. Raises if any table failed to sync.
        """
        headers = {
            "Authorization": f"Bearer {self._tokens.token(FABRIC_SCOPE)}",
            "Content-Type": "application/json",
        }
        what = "Refresh SQL endpoint metadata"
        response = self._http.request(
            "POST", self.refresh_url(self.sql_endpoint_id()), headers, b"{}"
        )
        _expect(response, (200, 202), what)
        if response.status == 202:
            location = self._wait(response, headers, what)
            response = self._http.request("GET", f"{location}/result", headers)
            _expect(response, (200,), f"{what} result")
        value = response.json().get("value")
        tables = (
            [t for t in value if isinstance(t, dict)] if isinstance(value, list) else []
        )
        failed = [
            str(t.get("tableName")) for t in tables if t.get("status") == "Failure"
        ]
        if failed:
            raise LoadError(f"{what} failed for {', '.join(failed)}")
        return tables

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
