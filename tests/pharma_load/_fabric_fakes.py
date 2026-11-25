"""Local Fabric CLI and OneLake fakes."""

from __future__ import annotations

import io
import json
import shutil
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from http import HTTPStatus
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse

import duckdb
import requests
from azure.core.credentials import AccessToken
from azure.core.pipeline.transport import RequestsTransport
from requests.adapters import BaseAdapter
from requests.structures import CaseInsensitiveDict
from urllib3 import HTTPResponse

from pharma_load.azure_auth import AzureTransport
from pharma_load.fabric_loader import CommandResult

WORKSPACE = "semantic-pharma"
WORKSPACE_ID = "11111111-1111-1111-1111-111111111111"
LAKEHOUSE_ID = "22222222-2222-2222-2222-222222222222"
LAKEHOUSE_PATH = f"/v1/workspaces/{WORKSPACE_ID}/lakehouses/{LAKEHOUSE_ID}"
REFRESH_PATH = f"/v1/workspaces/{WORKSPACE_ID}/sqlEndpoints/sql-1/refreshMetadata"
STORAGE_SCOPE = "https://storage.azure.com/.default"
# What the DFS service sends on a create, append or flush. The SDK reads them.
DFS_HEADERS = {
    "ETag": '"0x8DE0000000000B1"',
    "Last-Modified": "Tue, 24 Nov 2026 00:00:00 GMT",
}


@dataclass(frozen=True)
class Reply:
    status: int
    headers: Mapping[str, str] = field(default_factory=dict)
    body: bytes = b""


def _reply(status: int, payload: object = None, **headers: str) -> Reply:
    body = b"" if payload is None else json.dumps(payload).encode()
    return Reply(status, headers, body)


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
    """The OneLake DFS API and the Fabric REST API, over local files.

    ``transport`` serves it to every azure-core client, as a live service would.
    """

    onelake: Path
    lakehouse_db: Path
    running_polls: int = 1
    sql_endpoint: str | None = "pilot.datawarehouse.fabric.microsoft.com"
    fail_loads: bool = False
    refresh_failures: list[str] = field(default_factory=list)
    requests: list[tuple[str, str]] = field(default_factory=list)
    workspace_metadata: dict[str, str] = field(
        default_factory=lambda: {
            "id": WORKSPACE_ID,
            "displayName": WORKSPACE,
            "type": "Workspace",
        }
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

    @property
    def transport(self) -> AzureTransport:
        """A transport over this fake. Each call makes a new one, so none is shared."""
        session = requests.Session()
        session.trust_env = False
        session.mount("https://", _FakeAdapter(self))
        transport: AzureTransport = RequestsTransport(
            session=session, session_owner=False
        )
        return transport

    def request(
        self, method: str, url: str, headers: Mapping[str, str | bytes], body: bytes
    ) -> Reply:
        self.requests.append((method, url))
        assert str(headers["Authorization"]).startswith("Bearer ")
        parsed = urlparse(url)
        query = dict(part.split("=", 1) for part in parsed.query.split("&") if part)
        if parsed.netloc == "onelake.dfs.fabric.microsoft.com":
            return self._dfs(method, unquote(parsed.path), query, body)
        if method == "POST" and parsed.path.endswith("/load"):
            return self._start_load(parsed.path, json.loads(body))
        if method == "GET" and parsed.path == f"/v1/workspaces/{WORKSPACE_ID}":
            return _reply(200, self.workspace_metadata)
        if method == "GET" and parsed.path == LAKEHOUSE_PATH:
            payload = {
                **self.lakehouse_metadata,
                "properties": {
                    "sqlEndpointProperties": {
                        "id": "sql-1",
                        "connectionString": self.sql_endpoint,
                        "provisioningStatus": "Success",
                    }
                },
            }
            return _reply(200, payload)
        if method == "POST" and parsed.path == REFRESH_PATH:
            return self._start_refresh()
        if method == "GET" and parsed.path.endswith("/result"):
            return self._refresh_result(parsed.path.split("/")[-2])
        if method == "GET" and parsed.path.startswith("/v1/operations/"):
            return self._poll(parsed.path.rsplit("/", 1)[1])
        return _reply(404, {"errorCode": "NotFound"})

    def _dfs(self, method: str, path: str, query: dict[str, str], body: bytes) -> Reply:
        _, workspace, lakehouse, relative = path.split("/", 3)
        if (workspace, lakehouse) != (WORKSPACE_ID, LAKEHOUSE_ID):
            return Reply(404, {"x-ms-error-code": "ArtifactNotFound"})
        if method == "PUT" and query.get("resource") == "file":
            self._pending[relative] = bytearray()
            return Reply(201, DFS_HEADERS)
        buffer = self._pending.get(relative)
        if buffer is None:
            return Reply(404, {"x-ms-error-code": "PathNotFound"})
        position = int(query["position"])
        if query.get("action") == "append" and position == len(buffer):
            buffer.extend(body)
            return Reply(202, DFS_HEADERS)
        if query.get("action") == "flush" and position == len(buffer):
            target = self.onelake / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(bytes(buffer))
            return Reply(200, DFS_HEADERS)
        return Reply(400, {"x-ms-error-code": "InvalidFlushPosition"})

    def _start_load(self, path: str, body: dict[str, Any]) -> Reply:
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
        return Reply(
            202,
            {
                "Location": f"https://api.fabric.microsoft.com/v1/operations/{operation}",
                "Retry-After": "2",
            },
        )

    def _start_refresh(self) -> Reply:
        operation = f"op-{len(self._operations)}"
        self._operations[operation] = {"refresh": True, "polls": 0}
        return Reply(
            202,
            {
                "Location": f"https://api.fabric.microsoft.com/v1/operations/{operation}",
                "Retry-After": "2",
            },
        )

    def _refresh_result(self, operation: str) -> Reply:
        assert self._operations[operation].get("done")
        tables = [
            {"tableName": name, "status": "Failure"} for name in self.refresh_failures
        ] + [{"tableName": "MATERIAL_NDC_XREF", "status": "Success"}]
        return _reply(200, {"value": tables})

    def _poll(self, operation: str) -> Reply:
        state = self._operations[operation]
        state["polls"] += 1
        if state["polls"] <= self.running_polls:
            return _reply(200, {"status": "Running"})
        if state.get("refresh"):
            state["done"] = True
            return _reply(200, {"status": "Succeeded"})
        if self.fail_loads or not state["file"].is_file():
            error = {"errorCode": "PathNotFound", "message": "no file"}
            return _reply(200, {"status": "Failed", "error": error})
        lakehouse_load(
            self.lakehouse_db, state["schema"], state["table"], state["file"]
        )
        return _reply(200, {"status": "Succeeded"})


class _FakeAdapter(BaseAdapter):
    """Serves ``FakeOneLakeHttp`` to a ``requests`` session."""

    def __init__(self, fake: FakeOneLakeHttp) -> None:
        super().__init__()
        self._fake = fake

    def send(  # type: ignore[override]
        self, request: requests.PreparedRequest, **kwargs: object
    ) -> requests.Response:
        match request.body:
            case None:
                data = b""
            case bytes():
                data = request.body
            case str():
                data = request.body.encode()
            case other:
                raise TypeError(f"the fake cannot read a {type(other).__name__} body")
        reply = self._fake.request(
            request.method or "", request.url or "", request.headers, data
        )
        headers = {**reply.headers, "Content-Length": str(len(reply.body))}
        response = requests.Response()
        response.status_code = reply.status
        response.reason = HTTPStatus(reply.status).phrase
        response.headers = CaseInsensitiveDict(headers)
        response.raw = HTTPResponse(
            body=io.BytesIO(reply.body),
            headers=headers,
            status=reply.status,
            preload_content=False,
        )
        response.url = request.url or ""
        response.request = request
        return response

    def close(self) -> None:
        """Nothing to release: no connection is ever opened."""


class FakeTokens:
    """A ``TokenCredential`` that records the scope of every token it gives."""

    def __init__(self) -> None:
        self.scopes: list[str] = []

    def get_token(self, *scopes: str, **kwargs: Any) -> AccessToken:  # noqa: ANN401
        self.scopes.extend(scopes)
        return AccessToken("fake-token", 4_102_444_800)
