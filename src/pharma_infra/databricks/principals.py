"""``pharma-infra databricks principals``: one service principal and group per role.

Each role in eval/config/principals.yaml (FIELD_SALES, COMP_ANALYST,
MARKET_ACCESS and SUPPLY_PLANNER, Open 5) gets an account group named after
the role and an account service principal with the role's ``name``. Each
principal joins its group. Each group is assigned to the workspace as USER.
Account groups are used because workspace-local groups cannot be granted UC
privileges.

Each principal gets an OAuth secret. Its application id and secret go to the
root ``.env`` as PHARMA_DBX_<ROLE>_CLIENT_ID and PHARMA_DBX_<ROLE>_CLIENT_SECRET.
Each secret's expiry date goes to PHARMA_DBX_<ROLE>_SECRET_EXPIRES as
YYYY-MM-DD in UTC, or ``never``. The secret is never printed.

Needs a Databricks account admin. Cost: none.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime

from databricks.sdk.service.iam import (
    Group,
    Patch,
    PatchOp,
    PatchSchema,
    ServicePrincipal,
    WorkspacePermission,
)
from databricks.sdk.service.oauth2 import SecretInfo

from pharma_infra.core.cli import CommandGroup
from pharma_infra.core.context import Context, InfraConfigError, InfraError
from pharma_infra.core.roles import RoleNames, role_names
from pharma_settings import read_env_file

DEFAULT_SECRET_LIFETIME_S = "7776000"
ENV_NOTE = "Written by pharma-infra databricks principals"
NEVER = "never"

EPILOG = """\
actions:
  create  Create or reuse one account group per role and one service principal per
          role, named as in eval/config/principals.yaml. Adds each principal to its
          group and assigns each group to the workspace as USER. Creates an OAuth
          secret only for a role whose secret is missing from .env, or whose client
          id in .env is not the principal's application id. Writes
          PHARMA_DBX_<ROLE>_CLIENT_ID, PHARMA_DBX_<ROLE>_CLIENT_SECRET and
          PHARMA_DBX_<ROLE>_SECRET_EXPIRES to .env (mode 600), plus
          DATABRICKS_HOST when .env has none. The expiry is YYYY-MM-DD in UTC,
          or "never". For a kept secret with no expiry in .env, it reads the
          principal's secrets and writes the earliest expiry.
  show    Print each role's group id and the principal's application id.
          Never prints a secret.
  delete  Delete each role's principal when its application id is the
          PHARMA_DBX_<ROLE>_CLIENT_ID in .env, and each role group whose only
          members are principals being deleted. Warns and keeps the rest. Empties
          PHARMA_DBX_<ROLE>_CLIENT_ID, PHARMA_DBX_<ROLE>_CLIENT_SECRET and
          PHARMA_DBX_<ROLE>_SECRET_EXPIRES in .env for each role whose principal
          was deleted or did not exist, right after that role is done. A kept
          principal keeps its keys.

Every action stops when two groups or principals share a role's name.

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


def _only[T](kind: str, name: str, found: list[T]) -> T | None:
    """The one object called ``name``, or None. Refuses more than one."""
    if len(found) > 1:
        raise InfraError(
            f"{len(found)} account {kind} are named {name}. Expected at most one. "
            "Delete or rename the extra ones by hand, then re-run."
        )
    return found[0] if found else None


def _group_id(ctx: Context, name: str) -> str:
    """The id of the account group called ``name``. Empty when there is none."""

    def call() -> str:
        found = ctx.account().groups.list(
            filter=_scim_filter(name), attributes="id,displayName"
        )
        group = _only("groups", name, list(found))
        return (group.id or "") if group else ""

    return ctx.read(f"account groups list --filter '{_scim_filter(name)}'", call, "")


def _group_members(ctx: Context, gid: str) -> list[str]:
    """The SCIM ids of the group's members. List calls do not return members."""

    def call() -> list[str]:
        group = ctx.account().groups.get(gid)
        return [m.value or "" for m in group.members or []]

    return ctx.read(f"account groups get {gid}", call, [])


def _principal(ctx: Context, name: str) -> Principal | None:
    """The account service principal called ``name``, or None."""

    def call() -> Principal | None:
        found = ctx.account().service_principals.list(
            filter=_scim_filter(name), attributes="id,applicationId,displayName"
        )
        sp = _only("service principals", name, list(found))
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


def _expiry_date(raw: str | None) -> str | None:
    """An SDK expire_time as YYYY-MM-DD in UTC, ``never`` when unset, else None."""
    if not raw:
        return NEVER
    try:
        stamp = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        return None
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=UTC)
    return stamp.astimezone(UTC).date().isoformat()


def _new_secret(ctx: Context, sp_id: str, lifetime: str) -> tuple[str, str | None]:
    """Make an OAuth secret. Returns it and its expiry date.

    Only the call is logged, never its output. The expiry is None when the SDK
    returns a time that cannot be read.
    """
    response = ctx.change(
        f"account service-principal-secrets create {sp_id} --lifetime {lifetime}",
        lambda: ctx.account().service_principal_secrets.create(
            sp_id, lifetime=lifetime
        ),
    )
    if response is None:
        return "<secret>", "<expires>"
    if not response.secret:
        raise InfraError(f"Creating a secret for service principal {sp_id} failed")
    return response.secret, _expiry_date(response.expire_time)


def _stored_expiry(ctx: Context, names: RoleNames, sp_id: str) -> str | None:
    """The expiry of the role's kept secret, read from the account. None if unknown.

    The account cannot say which secret is the one in .env, so with several
    secrets this is the earliest expiry, with a warning, so env check warns early.
    """
    secrets: list[SecretInfo] = ctx.read(
        f"account service-principal-secrets list {sp_id}",
        lambda: list(ctx.account().service_principal_secrets.list(sp_id)),
        [],
    )
    if ctx.dry_run:
        return "<expires>"
    active = [s for s in secrets if (s.status or "ACTIVE") == "ACTIVE"]
    if not active:
        ctx.warn(
            f"Service principal {names.name} has no active secret in the account. "
            f"Leaving {names.dbx_secret_expires_key} empty."
        )
        return None
    dates = [_expiry_date(s.expire_time) for s in active]
    if None in dates:
        ctx.warn(
            f"A secret of {names.name} has an expiry time that cannot be read. "
            f"Leaving {names.dbx_secret_expires_key} empty."
        )
        return None
    if len(active) > 1:
        ctx.warn(
            f"Service principal {names.name} has {len(active)} active secrets, and "
            "the account cannot say which one is in .env. Writing the earliest "
            f"expiry to {names.dbx_secret_expires_key}."
        )
    known = [d for d in dates if d is not None and d != NEVER]
    return min(known) if known else NEVER


def _create_role(
    ctx: Context, names: RoleNames, workspace_id: str, pending: dict[str, str]
) -> None:
    """Create or reuse one role's group and principal, and store its secret.

    ``pending`` holds values to write with the first secret, then is emptied.
    """
    role = names.role.value
    # Look up both before creating either, so a duplicate name stops first.
    group = ctx.resources.group(role)
    gid = _group_id(ctx, group)
    sp = _principal(ctx, names.name)
    if gid:
        ctx.log(f"Group {group} exists with id {gid}.")
    else:
        gid = _create_group(ctx, group)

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
        if stored.get(names.dbx_secret_expires_key):
            return
        expires = _stored_expiry(ctx, names, sp.id)
        if expires is not None:
            ctx.save_env({**pending, names.dbx_secret_expires_key: expires}, ENV_NOTE)
            pending.clear()
        return
    lifetime = f"{ctx.get('DATABRICKS_SP_SECRET_LIFETIME_SECONDS')}s"
    secret, expires = _new_secret(ctx, sp.id, lifetime)
    if expires is None:
        ctx.warn(
            f"The new secret for {names.name} has an expiry time that cannot be "
            f"read. Leaving {names.dbx_secret_expires_key} empty."
        )
    values = {
        **pending,
        names.dbx_client_id_key: sp.application_id,
        names.dbx_client_secret_key: secret,
        names.dbx_secret_expires_key: expires or "",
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
        gid = _group_id(ctx, ctx.resources.group(names.role.value))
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


def _owned_principal(ctx: Context, names: RoleNames) -> str | None:
    """The SCIM id of the role's principal when .env holds its application id.

    Empty when there is no principal. None when it is kept with a warning, which
    also keeps the role's keys in .env. A dry run returns a placeholder.
    """
    role = names.role.value
    sp = _principal(ctx, names.name)
    if sp is None:
        return f"<sp-id-{role}>" if ctx.dry_run else ""
    client_id = ctx.get(names.dbx_client_id_key)
    if client_id and sp.application_id == client_id:
        return sp.id
    reason = (
        f"exists but {names.dbx_client_id_key} is empty in {ctx.env_file}"
        if not client_id
        else f"is not the one in {names.dbx_client_id_key}. It is not yours"
    )
    ctx.warn(
        f"Service principal {names.name} ({sp.application_id}) {reason}. "
        f"Not deleting it, and keeping {names.dbx_client_id_key}, "
        f"{names.dbx_client_secret_key} and {names.dbx_secret_expires_key} in "
        f"{ctx.env_file}."
    )
    return None


def _delete(ctx: Context, found: list[RoleNames]) -> None:
    ctx.confirm(
        f"Delete the role service principals and groups ({_roles(found)}), "
        f"and empty their keys in {ctx.env_file}?"
    )
    # Look up every role before the first delete, so a duplicate name anywhere
    # stops delete before it changes anything.
    sp_ids: dict[str, str | None] = {}
    gids: dict[str, str] = {}
    members: dict[str, list[str]] = {}
    for names in found:
        role = names.role.value
        sp_ids[role] = _owned_principal(ctx, names)
        gid = _group_id(ctx, ctx.resources.group(role)) or (
            f"<group-id-{role}>" if ctx.dry_run else ""
        )
        gids[role] = gid
        members[role] = _group_members(ctx, gid) if gid else []
    deleting = {sp_id for sp_id in sp_ids.values() if sp_id}
    for names in found:
        role = names.role.value
        gid = gids[role]
        others = [m for m in members[role] if m not in deleting]
        if sp_id := sp_ids[role]:
            _delete_principal(ctx, sp_id)
        # Empty the keys of a role whose principal was deleted or did not exist,
        # before its group and the next role, so .env matches the account if a
        # later delete fails.
        if sp_ids[role] is not None:
            keys = (
                names.dbx_client_id_key,
                names.dbx_client_secret_key,
                names.dbx_secret_expires_key,
            )
            ctx.save_env(dict.fromkeys(keys, ""), ENV_NOTE)
        if others:
            ctx.warn(
                f"Group {role} ({gid}) has members other than the role principals "
                "being deleted. Not deleting it."
            )
        elif gid:
            _delete_group(ctx, gid)


def run(ctx: Context, action: str) -> int:
    """Create, show or delete the role service principals and groups."""
    ctx.require_env("DATABRICKS_ACCOUNT_PROFILE")
    ctx.default_env("DATABRICKS_SP_SECRET_LIFETIME_SECONDS", DEFAULT_SECRET_LIFETIME_S)
    found = role_names(env=ctx.env)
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
