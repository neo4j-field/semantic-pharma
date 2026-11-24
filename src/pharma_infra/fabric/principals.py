"""``pharma-infra fabric principals``: one Entra app registration per role.

The harness signs in to the Lakehouse SQL analytics endpoint as each role's
service principal. eval/config/principals.yaml names the apps (``name``) and
the ``.env`` key names for their credentials (``fabric``). The credentials go
to the root ``.env``.

Each app gets a service principal, a client secret that expires after
FABRIC_PRINCIPAL_SECRET_DAYS, membership in the Entra group pharma-fabric-sps and
the Viewer role on the workspace. Viewer can read the SQL analytics endpoint with
T-SQL. A Fabric admin must allow the group to use Fabric APIs by hand.

These are separate from the Databricks-managed principals that
``pharma-infra databricks principals`` creates under the same names.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from pharma_eval.records import Role
from pharma_infra.core.cli import CommandGroup
from pharma_infra.core.context import Context, InfraConfigError, InfraError
from pharma_infra.core.roles import PRINCIPALS_YAML, FabricKeys, role_names
from pharma_infra.fabric.workspace import workspace_path
from pharma_settings.resources import DEFAULT_FABRIC_ROLE_GROUP

GROUP_NAME = DEFAULT_FABRIC_ROLE_GROUP
GROUP_DESCRIPTION = "semantic-pharma role service principals for Fabric"
WORKSPACE_ROLE = "Viewer"
DEFAULT_SECRET_DAYS = 30
SECRET_NAME = "pharma-infra"
ENV_NOTE = "Written by pharma-infra fabric principals"

EPILOG = """\
actions:
  create  Create or reuse one Entra app registration and service principal per role,
          named as in eval/config/principals.yaml. Adds them to the Entra group
          pharma-fabric-sps and gives each one Viewer on the workspace. Creates a
          client secret only for a role that has none in .env, and writes the
          tenant id, client ids and secrets to .env (mode 600).
  show    Print each app, its service principal, its secret expiry dates and the
          workspace roles. Never prints a secret.
  delete  Remove the workspace roles, delete the apps and the group, and empty
          their keys in .env. Only apps and the group you own are deleted.

Needs: FABRIC_WORKSPACE_NAME, "az login" with rights to create app registrations
       and groups, "fab auth login"
       FABRIC_PRINCIPAL_SECRET_DAYS (default 30, at most 365)
A Fabric admin must then allow pharma-fabric-sps under the tenant setting
"Service principals can call Fabric public APIs".
Cost: none. Entra objects and workspace roles are free.
"""


@dataclass(frozen=True)
class RolePrincipal:
    role: Role
    name: str
    keys: FabricKeys


def role_principals(env: Mapping[str, str] = os.environ) -> list[RolePrincipal]:
    """Every role with a ``fabric`` block in principals.yaml."""
    found = [
        RolePrincipal(r.role, r.name, r.fabric) for r in role_names(env=env) if r.fabric
    ]
    if not found:
        raise InfraConfigError(f"{PRINCIPALS_YAML} has no fabric block for any role")
    return found


def _tsv(ctx: Context, args: list[str]) -> str:
    """A read that may fail. Empty when it fails or in a dry run."""
    done = ctx.execute([*args, "-o", "tsv"])
    return done.stdout.strip() if done.returncode == 0 else ""


def _create(ctx: Context, placeholder: str, args: list[str]) -> str:
    return ctx.capture(placeholder, [*args, "-o", "tsv"]).strip()


def _signed_in_user(ctx: Context) -> str:
    return _create(
        ctx, "<my-object-id>", ["az", "ad", "signed-in-user", "show", "--query", "id"]
    )


def _owned(ctx: Context, kind: str, object_id: str, me: str) -> bool:
    owners = _tsv(ctx, ["az", "ad", kind, "owner", "list", "--id", object_id,
                        "--query", "[].id"])  # fmt: skip
    return me in owners.split()


def _find_app(ctx: Context, name: str, me: str) -> str:
    """The app id of the app called ``name`` that the signed-in user owns."""
    rows = _tsv(
        ctx,
        ["az", "ad", "app", "list", "--display-name", name,
         "--query", "[?displayName=='" + name + "'].[appId,id]"],
    )  # fmt: skip
    apps = [line.split("\t") for line in rows.splitlines() if line.strip()]
    if not apps:
        return ""
    if len(apps) > 1:
        raise InfraError(f"{len(apps)} Entra apps are named {name}. Remove the extras.")
    app_id, object_id = apps[0]
    if not _owned(ctx, "app", object_id, me):
        raise InfraError(
            f"Entra app {name} ({app_id}) exists but you do not own it. "
            "Pick another name in eval/config/principals.yaml or ask its owner."
        )
    return app_id


def _find_group(ctx: Context) -> str:
    group = ctx.resources.fabric_role_group
    return _tsv(ctx, ["az", "ad", "group", "show", "--group", group, "--query", "id"])


def _secret_days(ctx: Context) -> int:
    raw = ctx.default_env("FABRIC_PRINCIPAL_SECRET_DAYS", str(DEFAULT_SECRET_DAYS))
    if not raw.isdigit() or not 1 <= int(raw) <= 365:
        raise InfraConfigError(
            f"FABRIC_PRINCIPAL_SECRET_DAYS must be 1 to 365 days, not {raw!r}"
        )
    return int(raw)


def _create_all(ctx: Context, principals: list[RolePrincipal]) -> None:
    ws = workspace_path(ctx)
    days = _secret_days(ctx)
    names = ", ".join(p.name for p in principals)
    ctx.confirm(
        f"Create or reuse the Entra apps {names}, their service principals, "
        f"client secrets valid {days} days, and the group "
        f"{ctx.resources.fabric_role_group}, then give "
        f"each principal {WORKSPACE_ROLE} on {ws}? Entra objects cost nothing."
    )
    me = _signed_in_user(ctx)
    tenant = _create(
        ctx, "<tenant-id>", ["az", "account", "show", "--query", "tenantId"]
    )
    group = _find_group(ctx)
    if group:
        ctx.log(f"Group {ctx.resources.fabric_role_group} exists: {group}")
    else:
        group = _create(
            ctx,
            "<group-id>",
            [
                "az",
                "ad",
                "group",
                "create",
                "--display-name",
                ctx.resources.fabric_role_group,
                "--mail-nickname",
                ctx.resources.fabric_role_group,
                "--description",
                GROUP_DESCRIPTION,
                "--query",
                "id",
            ],
        )
    if not _owned(ctx, "group", group, me) and not ctx.dry_run:
        ctx.run(["az", "ad", "group", "owner", "add", "--group", group,
                 "--owner-object-id", me])  # fmt: skip

    stored = ctx.env
    values: dict[str, str] = {}
    end_date = (datetime.now(UTC) + timedelta(days=days)).strftime("%Y-%m-%d")
    sp_ids: dict[str, str] = {}
    for p in principals:
        app_id = _find_app(ctx, p.name, me)
        if app_id:
            ctx.log(f"App {p.name} exists: {app_id}")
        else:
            app_id = _create(
                ctx,
                f"<app-id-{p.role.value}>",
                ["az", "ad", "app", "create", "--display-name", p.name,
                 "--sign-in-audience", "AzureADMyOrg", "--query", "appId"],
            )  # fmt: skip
        sp_id = _tsv(ctx, ["az", "ad", "sp", "show", "--id", app_id, "--query", "id"])
        if not sp_id:
            sp_id = _create(
                ctx,
                f"<sp-object-id-{p.role.value}>",
                ["az", "ad", "sp", "create", "--id", app_id, "--query", "id"],
            )
        sp_ids[p.name] = sp_id
        member = _tsv(ctx, ["az", "ad", "group", "member", "check", "--group", group,
                            "--member-id", sp_id, "--query", "value"])  # fmt: skip
        if member.lower() != "true":
            ctx.run(["az", "ad", "group", "member", "add", "--group", group,
                     "--member-id", sp_id])  # fmt: skip
        has_secret = stored.get(p.keys.client_id) == app_id and stored.get(
            p.keys.client_secret
        )
        if has_secret:
            ctx.log(f"{ctx.env_file} already holds a secret for {p.name}. Keeping it.")
            continue
        # The output is the secret. capture() logs the command, never the output.
        secret = _create(
            ctx,
            "<secret>",
            ["az", "ad", "app", "credential", "reset", "--id", app_id, "--append",
             "--display-name", SECRET_NAME, "--end-date", end_date,
             "--query", "password", "--only-show-errors"],
        )  # fmt: skip
        values[p.keys.client_id] = app_id
        values[p.keys.client_secret] = secret
    for key in {p.keys.tenant_id for p in principals}:
        if stored.get(key) != tenant:
            values[key] = tenant
    if values:
        ctx.save_env(values, ENV_NOTE)

    for name, sp_id in sp_ids.items():
        ctx.log(f"Workspace role {WORKSPACE_ROLE} for {name}")
        ctx.run(["fab", "acl", "set", ws, "-I", sp_id, "-R", WORKSPACE_ROLE, "-f"])
    ctx.log(
        f"Next: a Fabric admin allows the group {ctx.resources.fabric_role_group} "
        "under the tenant "
        "setting 'Service principals can call Fabric public APIs'. "
        "See infra/README.md, Fabric settings."
    )


def _show(ctx: Context, principals: list[RolePrincipal]) -> None:
    stored = ctx.env
    me = _signed_in_user(ctx)
    group = _find_group(ctx)
    ctx.log(f"Group {ctx.resources.fabric_role_group}: {group or 'missing'}")
    for p in principals:
        app_id = _find_app(ctx, p.name, me)
        if not app_id:
            print(f"{p.role.value}: {p.name} missing")
            continue
        sp_id = _tsv(ctx, ["az", "ad", "sp", "show", "--id", app_id, "--query", "id"])
        expiry = _tsv(ctx, ["az", "ad", "app", "credential", "list", "--id", app_id,
                            "--query", "[].endDateTime"])  # fmt: skip
        in_env = stored.get(p.keys.client_id) == app_id and bool(
            stored.get(p.keys.client_secret)
        )
        print(
            f"{p.role.value}: {p.name} app {app_id} sp {sp_id or 'missing'} "
            f"secrets expire {expiry.split() or 'none'} "
            f"in .env: {'yes' if in_env else 'no'}"
        )
    ctx.run(["fab", "acl", "ls", workspace_path(ctx)], check=False)


def _delete(ctx: Context, principals: list[RolePrincipal]) -> None:
    ws = workspace_path(ctx)
    ctx.confirm(
        f"Delete the Entra apps {', '.join(p.name for p in principals)}, the group "
        f"{ctx.resources.fabric_role_group} and their {WORKSPACE_ROLE} roles on {ws}, "
        "and empty their "
        f"keys in {ctx.env_file}?"
    )
    me = _signed_in_user(ctx)
    for p in principals:
        app_id = _find_app(ctx, p.name, me) or (
            f"<app-id-{p.role.value}>" if ctx.dry_run else ""
        )
        if not app_id:
            ctx.log(f"App {p.name} does not exist.")
            continue
        # create assigned the role to the service principal's object id.
        sp_id = _tsv(ctx, ["az", "ad", "sp", "show", "--id", app_id, "--query", "id"])
        sp_id = sp_id or (f"<sp-object-id-{p.role.value}>" if ctx.dry_run else "")
        if sp_id:
            ctx.run(["fab", "acl", "rm", ws, "-I", sp_id, "-f"], check=False)
        ctx.run(["az", "ad", "app", "delete", "--id", app_id])
    group = _find_group(ctx) or ("<group-id>" if ctx.dry_run else "")
    if group and (ctx.dry_run or _owned(ctx, "group", group, me)):
        ctx.run(["az", "ad", "group", "delete", "--group", group])
    elif group:
        ctx.warn(
            f"Group {ctx.resources.fabric_role_group} ({group}) is not yours. "
            "Not deleting it."
        )
    keys = {
        key
        for p in principals
        for key in (p.keys.client_id, p.keys.client_secret, p.keys.tenant_id)
    }
    ctx.save_env(dict.fromkeys(sorted(keys), ""), ENV_NOTE)


def run(ctx: Context, action: str) -> int:
    """Create, show or delete the role principals for Fabric."""
    ctx.require_cmd("az", "fab")
    ctx.require_env("FABRIC_WORKSPACE_NAME")
    found = role_principals(ctx.env)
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
        "manage the role service principals",
        EPILOG,
        lambda args, ctx: run(ctx, args.action),
    )
    parser.add_argument("action", choices=["create", "show", "delete"])
