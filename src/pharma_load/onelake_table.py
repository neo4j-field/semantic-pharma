"""The OneLake table API (``https://onelake.table.fabric.microsoft.com/delta``).

``OneLakeTables.columns(schema, table)`` reads one Lakehouse table with the
Unity Catalog style get-table call and returns its columns in ``position``
order. The call is addressed by ids:
``/delta/{workspace_id}/{lakehouse_id}/api/2.1/unity-catalog/tables/{lakehouse_id}.{schema}.{table}``.
Learn's overview accepts ids or names in each segment; its get-table sample
shows only names.

One azure-core pipeline sends the call: ``RetryPolicy``, then a
``BearerTokenCredentialPolicy`` for the storage scope, which Learn says the
table endpoint accepts. Every failure raises ``OneLakeTableError``, a
``LoadError``: an azure-core error, a status of 400 or more, a body that does
not fit, and a table with no columns (``columns: null`` or ``[]``). A status
of 400 or more names the error_code and message of a Unity Catalog style
error body when the body has one.
"""

from __future__ import annotations

from urllib.parse import quote

from azure.core import PipelineClient
from azure.core.exceptions import AzureError
from azure.core.pipeline.policies import BearerTokenCredentialPolicy, RetryPolicy
from azure.core.rest import HttpRequest, HttpResponse
from pydantic import BaseModel, ConfigDict, ValidationError

from pharma_load.azure_auth import AzureAuth
from pharma_load.azure_errors import azure_reason
from pharma_load.report import LoadError

ONELAKE_TABLE_API = "https://onelake.table.fabric.microsoft.com/delta"
STORAGE_SCOPE = "https://storage.azure.com/.default"


class OneLakeTableError(LoadError):
    """A OneLake table API call failed. The message names the table and status."""


class TableColumn(BaseModel):
    """One column of a get-table response."""

    model_config = ConfigDict(frozen=True, extra="ignore")

    name: str
    type_name: str
    nullable: bool
    position: int


class _Table(BaseModel):
    model_config = ConfigDict(frozen=True, extra="ignore")

    columns: list[TableColumn] | None = None


class _UcError(BaseModel):
    """A Unity Catalog style error body."""

    model_config = ConfigDict(frozen=True, extra="ignore")

    error_code: str
    message: str | None = None


class OneLakeTables:
    """The tables of one Lakehouse, read through the OneLake table API."""

    def __init__(self, auth: AzureAuth, workspace_id: str, lakehouse_id: str) -> None:
        self._workspace_id = workspace_id
        self._lakehouse_id = lakehouse_id
        policies = [
            RetryPolicy(),
            BearerTokenCredentialPolicy(auth.credential, STORAGE_SCOPE),
        ]
        # When auth.transport is None, PipelineClient builds its own transport,
        # which is never closed, the same as fabric_api.py.
        self._client = PipelineClient[HttpRequest, HttpResponse](
            ONELAKE_TABLE_API, policies=policies, transport=auth.transport
        )

    def table_url(self, schema: str, table: str) -> str:
        """The get-table URL for ``schema.table``."""
        catalog = quote(self._lakehouse_id, safe="")
        full_name = ".".join((catalog, quote(schema, safe=""), quote(table, safe="")))
        return (
            f"{ONELAKE_TABLE_API}/{quote(self._workspace_id, safe='')}/{catalog}"
            f"/api/2.1/unity-catalog/tables/{full_name}"
        )

    def columns(self, schema: str, table: str) -> tuple[TableColumn, ...]:
        """The columns of ``schema.table`` in position order. None found raises."""
        call = f"OneLake table API GET {schema}.{table} failed"
        try:
            response = self._client.send_request(
                HttpRequest("GET", self.table_url(schema, table))
            )
        except AzureError as error:
            raise OneLakeTableError(f"{call}: {azure_reason(error)}") from error
        if response.status_code >= 400:
            try:
                detail: _UcError | None = _UcError.model_validate_json(response.content)
            except ValidationError:
                detail = None  # Not a Unity Catalog error body; the status says enough.
            said = ""
            if detail:
                said = f": {detail.error_code}"
                if detail.message:
                    said += f": {detail.message}"
            raise OneLakeTableError(f"{call}: HTTP {response.status_code}{said}")
        try:
            found = _Table.model_validate_json(response.content)
        except ValidationError as error:
            raise OneLakeTableError(f"{call}: the response is malformed") from error
        if not found.columns:
            raise OneLakeTableError(f"{call}: the response has no columns")
        return tuple(sorted(found.columns, key=lambda column: column.position))
