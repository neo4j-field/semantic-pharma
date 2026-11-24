"""Local Fabric CLI and OneLake fakes."""

from __future__ import annotations

import json
import shutil
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse

import duckdb

from pharma_load.fabric_loader import (
    CommandResult,
    HttpResponse,
)

WORKSPACE = "semantic-pharma"
WORKSPACE_ID = "11111111-1111-1111-1111-111111111111"
LAKEHOUSE_ID = "22222222-2222-2222-2222-222222222222"
LAKEHOUSE_PATH = f"/v1/workspaces/{WORKSPACE_ID}/lakehouses/{LAKEHOUSE_ID}"
REFRESH_PATH = f"/v1/workspaces/{WORKSPACE_ID}/sqlEndpoints/sql-1/refreshMetadata"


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
    sql_endpoint: str | None = "pilot.datawarehouse.fabric.microsoft.com"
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
                "properties": {
                    "sqlEndpointProperties": {
                        "id": "sql-1",
                        "connectionString": self.sql_endpoint,
                    }
                },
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


class FakeTokens:
    def __init__(self) -> None:
        self.scopes: list[str] = []

    def token(self, scope: str) -> str:
        self.scopes.append(scope)
        return "fake-token"
