"""``pharma-infra databricks principals``: one service principal and group per role.

Each role in eval/config/principals.yaml (FIELD_SALES, COMP_ANALYST,
MARKET_ACCESS and SUPPLY_PLANNER, Open 5) gets an account group named after
the role and an account service principal with the role's ``name``. Each
principal joins its group. Each group is assigned to the workspace as USER.
Account groups are used because workspace-local groups cannot be granted UC
privileges.

Each principal gets an OAuth secret. Its application id and secret go to the
root ``.env`` as PHARMA_DBX_<ROLE>_CLIENT_ID and PHARMA_DBX_<ROLE>_CLIENT_SECRET.
The secret is never printed.

Needs a Databricks account admin. Cost: none.
"""

from __future__ import annotations

from dataclasses import dataclass

from databricks.sdk.service.iam import (
    Group,
    Patch,
    PatchOp,
    PatchSchema,
    ServicePrincipal,
    WorkspacePermission,
)

from pharma_infra.core.cli import CommandGroup
from pharma_infra.core.context import Context, InfraConfigError, InfraError
from pharma_infra.core.roles import RoleNames, role_names
from pharma_settings import read_env_file

DEFAULT_SECRET_LIFETIME_S = "7776000"
ENV_NOTE = "Written by pharma-infra databricks principals"

EPILOG = """\
actions:
  create  Create or reuse one account group per role and one service principal per
          role, named as in eval/config/principals.yaml. Adds each principal to its
          group and assigns each group to the workspace as USER. Creates an OAuth
          secret only for a role whose secret is missing from .env, or whose client
          id in .env is not the principal's application id. Writes
          PHARMA_DBX_<ROLE>_CLIENT_ID and PHARMA_DBX_<ROLE>_CLIENT_SECRET to .env
          (mode 600), plus DATABRICKS_HOST when .env has none.
  show    Print each role's group id and the principal's application id.
          Never prints a secret.
  delete  Delete the principals and groups, and empty their keys in .env.

The roles are FIELD_SALES, COMP_ANALYST, MARKET_ACCESS and SUPPLY_PLANNER.
Account groups are used because workspace-local groups cannot be granted UC
privileges.

Needs: a Databricks account admin
       DATABRICKS_ACCOUNT_PROFILE  profile for https://accounts.azuredatabricks.net
                                   with account_id
       DATABRICKS_WORKSPACE_ID     numeric workspace id, for the workspace
                                   assignment (create)
       DATABRICKS_HOST             workspace URL, written to .env when it has none
                                   (create)
       DATABRICKS_SP_SECRET_LIFETIME_SECONDS (default 7776000, which is 90 days)
Cost: none.
"""


@dataclass(frozen=True)
class Principal:
    """One service principal's SCIM id and OAuth application id."""

    id: str
    application_id: str


def _roles(found: list[RoleNames]) -> str:
    return " ".join(r.role.value for r in found)


def _number(name: str, value: str) -> int:
    if not value.isdigit():
        raise InfraConfigError(f"{name} must be a number, not {value!r}")
    return int(value)


def _scim_filter(name: str) -> str:
    return f'displayName eq "{name}"'


def _group_id(ctx: Context, name: str) -> str:
    """The id of the account group called ``name``. Empty when there is none."""

    def call() -> str:
        found = ctx.account().groups.list(
            filter=_scim_filter(name), attributes="id,displayName"
        )
        group = next(iter(found), None)
        return (group.id or "") if group else ""

    return ctx.read(f"account groups list --filter '{_scim_filter(name)}'", call, "")


def _principal(ctx: Context, name: str) -> Principal | None:
    """The account service principal called ``name``, or None."""

    def call() -> Principal | None:
        found = ctx.account().service_principals.list(
            filter=_scim_filter(name), attributes="id,applicationId,displayName"
        )
        sp = next(iter(found), None)
        return Principal(sp.id or "", sp.application_id or "") if sp else None

    label = f"account service-principals list --filter '{_scim_filter(name)}'"
    return ctx.read(label, call, None)


def _create_group(ctx: Context, role: str) -> str:
    group: Group | None = ctx.change(
        f"account groups create --display-name {role}",
        lambda: ctx.account().groups.create(display_name=role),
    )
    if group is None:
        return f"<group-id-{role}>"
    if not group.id:
        raise InfraError(f"Creating group {role} returned no id")
    return group.id


def _create_principal(ctx: Context, names: RoleNames) -> Principal:
    sp: ServicePrincipal | None = ctx.change(
        f"account service-principals create --display-name {names.name}",
        lambda: ctx.account().service_principals.create(display_name=names.name),
    )
    role = names.role.value
    if sp is None:
        return Principal(f"<sp-id-{role}>", f"<app-id-{role}>")
    if not sp.id or not sp.application_id:
        raise InfraError(f"Creating service principal {names.name} returned no id")
    return Principal(sp.id, sp.application_id)


def _new_secret(ctx: Context, sp_id: str, lifetime: str) -> str:
    """Make an OAuth secret. Only the call is logged, never its output."""
    response = ctx.change(
        f"account service-principal-secrets create {sp_id} --lifetime {lifetime}",
        lambda: ctx.account().service_principal_secrets.create(
            sp_id, lifetime=lifetime
        ),
    )
    if response is None:
        return "<secret>"
    if not response.secret:
        raise InfraError(f"Creating a secret for service principal {sp_id} failed")
    return response.secret


def _create_role(
    ctx: Context, names: RoleNames, workspace_id: str, pending: dict[str, str]
) -> None:
    """Create or reuse one role's group and principal, and store its secret.

    ``pending`` holds values to write with the first secret, then is emptied.
    """
    role = names.role.value
    gid = _group_id(ctx, role)
    if gid:
        ctx.log(f"Group {role} exists with id {gid}.")
    else:
        gid = _create_group(ctx, role)

    sp = _principal(ctx, names.name)
    if sp:
        ctx.log(f"Service principal {names.name} exists.")
    else:
        sp = _create_principal(ctx, names)

    # SCIM add is a no-op when the principal is already a member.
    member = Patch(op=PatchOp.ADD, path="members", value=[{"value": sp.id}])
    ctx.change(
        f"account groups patch {gid} add members {sp.id}",
        lambda: ctx.account().groups.patch(
            gid,
            operations=[member],
            schemas=[PatchSchema.URN_IETF_PARAMS_SCIM_API_MESSAGES_2_0_PATCH_OP],
        ),
    )
    ctx.change(
        f"account workspace-assignment update {workspace_id} {gid} USER",
        lambda: ctx.account().workspace_assignment.update(
            _number("DATABRICKS_WORKSPACE_ID", workspace_id),
            _number(f"group id of {role}", gid),
            permissions=[WorkspacePermission.USER],
        ),
    )

    stored = ctx.env
    if stored.get(names.dbx_client_id_key) == sp.application_id and stored.get(
        names.dbx_client_secret_key
    ):
        ctx.log(f"{ctx.env_file} already holds a secret for {names.name}. Keeping it.")
        return
    lifetime = f"{ctx.get('DATABRICKS_SP_SECRET_LIFETIME_SECONDS')}s"
    secret = _new_secret(ctx, sp.id, lifetime)
    values = {
        **pending,
        names.dbx_client_id_key: sp.application_id,
        names.dbx_client_secret_key: secret,
    }
    ctx.save_env(values, ENV_NOTE)
    pending.clear()


def _create_all(ctx: Context, found: list[RoleNames]) -> None:
    ctx.require_env("DATABRICKS_WORKSPACE_ID", "DATABRICKS_HOST")
    workspace_id = ctx.get("DATABRICKS_WORKSPACE_ID")
    if not ctx.dry_run:
        # Check before anything is created. A dry run may hold a placeholder.
        _number("DATABRICKS_WORKSPACE_ID", workspace_id)
    ctx.confirm(
        "Create account groups and service principals for: "
        f"{_roles(found)}? They cost nothing."
    )
    current = read_env_file(ctx.env_file) if ctx.env_file.is_file() else {}
    pending = (
        {}
        if current.get("DATABRICKS_HOST")
        else {"DATABRICKS_HOST": ctx.get("DATABRICKS_HOST")}
    )
    for names in found:
        _create_role(ctx, names, workspace_id, pending)
    if pending:
        ctx.save_env(pending, ENV_NOTE)
    ctx.log("Next: pharma-infra databricks grants")


def _show(ctx: Context, found: list[RoleNames]) -> None:
    for names in found:
        gid = _group_id(ctx, names.role.value)
        sp = _principal(ctx, names.name)
        app_id = sp.application_id if sp else ""
        print(f"{names.role.value} group={gid} sp={app_id}")


def _delete_principal(ctx: Context, sp_id: str) -> None:
    ctx.change(
        f"account service-principals delete {sp_id}",
        lambda: ctx.account().service_principals.delete(sp_id),
    )


def _delete_group(ctx: Context, gid: str) -> None:
    ctx.change(f"account groups delete {gid}", lambda: ctx.account().groups.delete(gid))


def _delete(ctx: Context, found: list[RoleNames]) -> None:
    ctx.confirm(
        f"Delete the role service principals and groups ({_roles(found)}), "
        f"and empty their keys in {ctx.env_file}?"
    )
    for names in found:
        role = names.role.value
        sp = _principal(ctx, names.name)
        sp_id = sp.id if sp else (f"<sp-id-{role}>" if ctx.dry_run else "")
        if sp_id:
            _delete_principal(ctx, sp_id)
        gid = _group_id(ctx, role) or (f"<group-id-{role}>" if ctx.dry_run else "")
        if gid:
            _delete_group(ctx, gid)
    keys = [
        key for n in found for key in (n.dbx_client_id_key, n.dbx_client_secret_key)
    ]
    ctx.save_env(dict.fromkeys(keys, ""), ENV_NOTE)


def run(ctx: Context, action: str) -> int:
    """Create, show or delete the role service principals and groups."""
    ctx.require_env("DATABRICKS_ACCOUNT_PROFILE")
    ctx.default_env("DATABRICKS_SP_SECRET_LIFETIME_SECONDS", DEFAULT_SECRET_LIFETIME_S)
    found = role_names()
    match action:
        case "create":
            _create_all(ctx, found)
        case "show":
            _show(ctx, found)
        case "delete":
            _delete(ctx, found)
        case _:
            raise InfraError(f"unknown principals action {action}")
    return 0


def register(group: CommandGroup) -> None:
    parser = group.command(
        "principals",
        "manage the role service principals and account groups",
        EPILOG,
        lambda args, ctx: run(ctx, args.action),
    )
    parser.add_argument("action", choices=["create", "show", "delete"])
