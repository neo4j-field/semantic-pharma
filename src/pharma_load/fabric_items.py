"""Fabric item operations: workspaces, capacities, lakehouses, roles and loads.

``FabricItems`` wraps one ``FabricClient`` and returns frozen models. Name
lookups return None for no match and raise for two or more. Every failure is
a ``FabricApiError`` from ``fabric_api``. A create whose target already
exists raises ``FabricConflictError``.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Literal
from urllib.parse import quote

from pydantic import JsonValue

from pharma_load.fabric_api import (
    ErrorDetail,
    FabricApiError,
    FabricClient,
    FabricConflictError,
    FabricModel,
    Page,
    one_named,
    parse,
)

WorkspaceRole = Literal["Admin", "Member", "Contributor", "Viewer"]

# The error codes that say a create's target already exists, at any status.
# Learn documents ItemDisplayNameAlreadyInUse for create lakehouse, with no
# status. It documents none for create workspace or add role assignment:
# WorkspaceNameAlreadyExists is the code Microsoft's fabric-toolbox shows
# with a 409, and PrincipalAlreadyHasWorkspaceRolePermissions is assumed.
LAKEHOUSE_EXISTS = frozenset({"ItemDisplayNameAlreadyInUse"})
WORKSPACE_EXISTS = frozenset({"WorkspaceNameAlreadyExists"})
ROLE_EXISTS = frozenset({"PrincipalAlreadyHasWorkspaceRolePermissions"})

# The ``what`` each name lookup passes to ``one_named``. Its errors carry it.
WORKSPACES = "workspaces"
CAPACITIES = "capacities"
LAKEHOUSES = "lakehouses"


@contextmanager
def _exists_is_conflict(codes: frozenset[str]) -> Iterator[None]:
    """Raise ``FabricConflictError`` for an error whose code is in ``codes``.

    A 409 is already a ``FabricConflictError``, whatever its code.
    """
    try:
        yield
    except FabricConflictError:
        raise
    except FabricApiError as error:
        if error.error_code not in codes:
            raise
        raise FabricConflictError(
            str(error), status=error.status, error_code=error.error_code
        ) from error


class _Named(FabricModel):
    id: str
    display_name: str


class Workspace(_Named):
    type: str
    capacity_id: str | None = None


class Capacity(_Named):
    sku: str
    region: str
    state: str


class Item(_Named):
    """A created item. Create responses carry no ``properties``."""

    workspace_id: str


class SqlEndpointProperties(FabricModel):
    connection_string: str | None
    id: str | None
    provisioning_status: Literal["InProgress", "Success", "Failed"]


class LakehouseProperties(FabricModel):
    sql_endpoint_properties: SqlEndpointProperties | None = None
    default_schema: str | None = None


class Lakehouse(Item):
    properties: LakehouseProperties


class Principal(FabricModel):
    id: str
    type: str
    display_name: str | None = None


class RoleAssignment(FabricModel):
    id: str
    principal: Principal
    role: WorkspaceRole


class TableSyncStatus(FabricModel):
    table_name: str
    status: Literal["Success", "Failure", "NotRun"]
    error: ErrorDetail | None = None


class TableSyncStatuses(FabricModel):
    value: list[TableSyncStatus]


class FabricItems:
    """The Fabric item calls the loader, workspace and principal steps use."""

    def __init__(self, client: FabricClient) -> None:
        self._client = client

    def get_workspace(self, workspace_id: str) -> Workspace:
        return parse(Workspace, self._client.send("GET", f"/workspaces/{workspace_id}"))

    def list_workspaces(self) -> list[Workspace]:
        return self._client.list_all(Page[Workspace], "/workspaces")

    def find_workspace(self, name: str) -> Workspace | None:
        return one_named(self.list_workspaces(), name, WORKSPACES)

    def create_workspace(self, name: str, capacity_id: str) -> Workspace:
        """Create a workspace. One with the name already raises a conflict."""
        body: JsonValue = {"displayName": name, "capacityId": capacity_id}
        with _exists_is_conflict(WORKSPACE_EXISTS):
            response = self._client.send("POST", "/workspaces", body)
        return parse(Workspace, response)

    def delete_workspace(self, workspace_id: str) -> None:
        self._client.send("DELETE", f"/workspaces/{workspace_id}")

    def list_capacities(self) -> list[Capacity]:
        return self._client.list_all(Page[Capacity], "/capacities")

    def find_capacity(self, name: str) -> Capacity | None:
        return one_named(self.list_capacities(), name, CAPACITIES)

    def get_lakehouse(self, workspace_id: str, lakehouse_id: str) -> Lakehouse:
        path = f"/workspaces/{workspace_id}/lakehouses/{lakehouse_id}"
        return parse(Lakehouse, self._client.send("GET", path))

    def list_lakehouses(self, workspace_id: str) -> list[Lakehouse]:
        path = f"/workspaces/{workspace_id}/lakehouses"
        return self._client.list_all(Page[Lakehouse], path)

    def find_lakehouse(self, workspace_id: str, name: str) -> Lakehouse | None:
        return one_named(self.list_lakehouses(workspace_id), name, LAKEHOUSES)

    def create_lakehouse(self, workspace_id: str, name: str) -> Item:
        """Create a schema-enabled lakehouse. Read it back for its SQL endpoint.

        A name already in use raises a conflict, from the POST or the operation.
        """
        path = f"/workspaces/{workspace_id}/lakehouses"
        body: JsonValue = {
            "displayName": name,
            "creationPayload": {"enableSchemas": True},
        }
        with _exists_is_conflict(LAKEHOUSE_EXISTS):
            response = self._client.send_for_result("POST", path, body)
        return parse(Item, response)

    def load_table(
        self,
        workspace_id: str,
        lakehouse_id: str,
        schema: str,
        table: str,
        relative_path: str,
    ) -> None:
        """Overwrite a table from one parquet file and wait for the load."""
        path = (
            f"/workspaces/{workspace_id}/lakehouses/{lakehouse_id}"
            f"/schemas/{quote(schema)}/tables/{quote(table)}/load?beta=True"
        )
        body: JsonValue = {
            "relativePath": relative_path,
            "pathType": "File",
            "mode": "Overwrite",
            "recursive": False,
            "formatOptions": {"format": "Parquet"},
        }
        self._client.send_and_wait("POST", path, body)

    def refresh_sql_endpoint(
        self, workspace_id: str, sql_endpoint_id: str
    ) -> list[TableSyncStatus]:
        """Refresh the endpoint's metadata. Any table with ``Failure`` raises."""
        path = f"/workspaces/{workspace_id}/sqlEndpoints/{sql_endpoint_id}"
        response = self._client.send_for_result("POST", f"{path}/refreshMetadata", {})
        statuses = parse(TableSyncStatuses, response).value
        failed = [s.table_name for s in statuses if s.status == "Failure"]
        if failed:
            raise FabricApiError(
                f"SQL endpoint {sql_endpoint_id} failed to sync {failed}"
            )
        return statuses

    def list_role_assignments(self, workspace_id: str) -> list[RoleAssignment]:
        path = f"/workspaces/{workspace_id}/roleAssignments"
        return self._client.list_all(Page[RoleAssignment], path)

    def add_role_assignment(
        self, workspace_id: str, principal_id: str, role: WorkspaceRole
    ) -> RoleAssignment:
        """Give a service principal a role. One that has a role raises a conflict."""
        path = f"/workspaces/{workspace_id}/roleAssignments"
        body: JsonValue = {
            "principal": {"id": principal_id, "type": "ServicePrincipal"},
            "role": role,
        }
        with _exists_is_conflict(ROLE_EXISTS):
            response = self._client.send("POST", path, body)
        return parse(RoleAssignment, response)

    def update_role_assignment(
        self, workspace_id: str, assignment_id: str, role: WorkspaceRole
    ) -> RoleAssignment:
        path = f"/workspaces/{workspace_id}/roleAssignments/{assignment_id}"
        return parse(RoleAssignment, self._client.send("PATCH", path, {"role": role}))

    def delete_role_assignment(self, workspace_id: str, assignment_id: str) -> None:
        path = f"/workspaces/{workspace_id}/roleAssignments/{assignment_id}"
        self._client.send("DELETE", path)
