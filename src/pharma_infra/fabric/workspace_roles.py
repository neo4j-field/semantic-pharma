"""Fabric workspace roles for one service principal, over the Fabric REST API.

These replace ``fab acl set -f``, ``fab acl rm`` and ``fab acl ls``. Each call
goes through ``ctx.read`` or ``ctx.change``, so a dry run logs the REST label
and sends nothing. The Fabric client is built only on a real run.

``assign_role`` keeps the overwrite of ``fab acl set -f``: a principal that
already has another role is changed to the requested one with a PATCH.
A failed read raises ``FabricApiError``. It never reads as "no role".
"""

from __future__ import annotations

import sys
from dataclasses import dataclass
from typing import Literal

from pharma_infra.core.context import Context, InfraError
from pharma_load.fabric_api import (
    FabricClient,
    FabricConflictError,
    FabricNotFoundError,
)
from pharma_load.fabric_items import FabricItems, RoleAssignment, WorkspaceRole

RoleAction = Literal["added", "kept", "updated", "removed", "absent", "dry-run"]


@dataclass(frozen=True)
class RoleChange:
    """What a role call did, and the assignment it left or removed."""

    action: RoleAction
    assignment: RoleAssignment | None


def _items(ctx: Context) -> FabricItems:
    return FabricItems(FabricClient(ctx.azure()))


def _path(workspace_id: str) -> str:
    return f"/v1/workspaces/{workspace_id}/roleAssignments"


def _only_match(
    assignments: list[RoleAssignment], workspace_id: str, principal_id: str
) -> RoleAssignment | None:
    """The one assignment for ``principal_id``. Two or more raise."""
    matches = [
        a for a in assignments if a.principal.id.casefold() == principal_id.casefold()
    ]
    if len(matches) > 1:
        raise InfraError(
            f"Principal {principal_id} has {len(matches)} role assignments on "
            f"workspace {workspace_id}. Remove the extras in the Fabric portal."
        )
    return matches[0] if matches else None


def _check_role(
    got: RoleAssignment, workspace_id: str, principal_id: str, role: WorkspaceRole
) -> RoleAssignment:
    if got.role != role:
        raise InfraError(
            f"Fabric answered role {got.role} for principal {principal_id} on "
            f"workspace {workspace_id}, not {role}."
        )
    return got


def _assign(
    ctx: Context, workspace_id: str, principal_id: str, role: WorkspaceRole
) -> RoleChange:
    items = _items(ctx)
    path = _path(workspace_id)
    try:
        added = items.add_role_assignment(workspace_id, principal_id, role)
    except FabricConflictError:
        pass  # The principal has a role already. Find it below.
    else:
        return RoleChange("added", _check_role(added, workspace_id, principal_id, role))
    listed: list[RoleAssignment] = ctx.read(
        f"GET {path}", lambda: items.list_role_assignments(workspace_id), []
    )
    found = _only_match(listed, workspace_id, principal_id)
    if found is None:
        raise InfraError(
            f"Fabric says principal {principal_id} already has a role on workspace "
            f"{workspace_id}, but no role assignment lists it."
        )
    if found.role == role:
        ctx.log(f"Principal {principal_id} already has role {role}.")
        return RoleChange("kept", found)
    ctx.log(f"Changing principal {principal_id} from role {found.role} to {role}.")
    # _assign runs only on a real run, inside assign_role's ctx.change, so the
    # PATCH is sent directly and its label logged in the same "+ " form.
    ctx.log(f"+ PATCH {path}/{found.id}")
    updated = items.update_role_assignment(workspace_id, found.id, role)
    return RoleChange("updated", _check_role(updated, workspace_id, principal_id, role))


def assign_role(
    ctx: Context, workspace_id: str, principal_id: str, role: WorkspaceRole
) -> RoleChange:
    """Give ``principal_id`` the role, adding it or changing the one it has."""
    change = ctx.change(
        f"POST {_path(workspace_id)}",
        lambda: _assign(ctx, workspace_id, principal_id, role),
    )
    return RoleChange("dry-run", None) if change is None else change


def remove_role(ctx: Context, workspace_id: str, principal_id: str) -> RoleChange:
    """Remove the role of ``principal_id``. No role logs and returns."""
    path = _path(workspace_id)
    assignments: list[RoleAssignment] | None = ctx.read(
        f"GET {path}", lambda: _items(ctx).list_role_assignments(workspace_id), None
    )
    if assignments is None:
        # A dry run: log the DELETE label. The call is never made.
        ctx.change(f"DELETE {path}/<assignment-id>", lambda: None)
        return RoleChange("dry-run", None)
    found = _only_match(assignments, workspace_id, principal_id)
    if found is None:
        ctx.log(
            f"Principal {principal_id} has no role on workspace {workspace_id}. "
            "Nothing to remove."
        )
        return RoleChange("absent", None)
    try:
        ctx.change(
            f"DELETE {path}/{found.id}",
            lambda: _items(ctx).delete_role_assignment(workspace_id, found.id),
        )
    except FabricNotFoundError:
        # Removed between the list and the DELETE. Any other error raises.
        ctx.log(
            f"Principal {principal_id} lost its role on workspace {workspace_id} "
            "before the DELETE. Nothing to remove."
        )
        return RoleChange("absent", found)
    return RoleChange("removed", found)


def print_roles(ctx: Context, workspace_id: str) -> tuple[RoleAssignment, ...]:
    """Print one JSON line per role assignment on the workspace."""
    assignments: list[RoleAssignment] = ctx.read(
        f"GET {_path(workspace_id)}",
        lambda: _items(ctx).list_role_assignments(workspace_id),
        [],
    )
    for assignment in assignments:
        sys.stdout.write(assignment.model_dump_json(by_alias=True) + "\n")
    return tuple(assignments)
