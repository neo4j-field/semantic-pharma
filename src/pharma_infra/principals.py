"""``pharma-infra fabric principals``: one Entra app registration per role.

The harness signs in to the Lakehouse SQL analytics endpoint as each role's
service principal. eval/config/principals.yaml names the apps (``name``), the
secrets file (``secrets.fabric_env``) and the key names in it (``fabric``).

Each app gets a service principal, a client secret that expires after
FABRIC_PRINCIPAL_SECRET_DAYS, membership in the Entra group pharma-fabric-sps and
the Viewer role on the workspace. Viewer can read the SQL analytics endpoint with
T-SQL. A Fabric admin must allow the group to use Fabric APIs by hand.

These are separate from the Databricks-managed principals that
infra/databricks/principals.sh creates under the same names.
"""

from __future__ import annotations

import os
import shlex
import tempfile
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

from pharma_eval.agent.config import FabricCredentials, load_principals
from pharma_eval.records import Role
from pharma_infra.common import (
    REPO_DIR,
    Context,
    InfraConfigError,
    InfraError,
    read_env_file,
)
from pharma_infra.fabric import workspace_path

PRINCIPALS_YAML = REPO_DIR / "eval" / "config" / "principals.yaml"
GROUP_NAME = "pharma-fabric-sps"
GROUP_DESCRIPTION = "semantic-pharma role service principals for Fabric"
WORKSPACE_ROLE = "Viewer"
DEFAULT_SECRET_DAYS = 30
SECRET_NAME = "pharma-infra"


@dataclass(frozen=True)
class RolePrincipal:
    role: Role
    name: str
    keys: FabricCredentials


def role_principals(ctx: Context) -> list[RolePrincipal]:
    """Every role with a ``fabric`` block in principals.yaml."""
    loaded = load_principals(PRINCIPALS_YAML, ctx.env)
    found = [
        RolePrincipal(role, p.name, p.fabric)
        for role, p in loaded.items()
        if p.fabric is not None
    ]
    if not found:
        raise InfraConfigError(f"{PRINCIPALS_YAML} has no fabric block for any role")
    files = {p.keys.env_file for p in found}
    if len(files) != 1:
        raise InfraConfigError(f"{PRINCIPALS_YAML} names more than one fabric_env file")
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
    return _tsv(ctx, ["az", "ad", "group", "show", "--group", GROUP_NAME,
                      "--query", "id"])  # fmt: skip


def _env_file(principals: list[RolePrincipal]) -> Path:
    return principals[0].keys.env_file


def write_secrets(path: Path, values: dict[str, str]) -> None:
    """Replace ``path`` with ``KEY='value'`` lines, mode 600, in one rename."""
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(
                "# Written by pharma-infra fabric principals. Do not commit.\n"
            )
            for key, value in values.items():
                handle.write(f"{key}={shlex.quote(value)}\n")
        Path(tmp).chmod(0o600)
        Path(tmp).replace(path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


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
    env_file = _env_file(principals)
    names = ", ".join(p.name for p in principals)
    ctx.confirm(
        f"Create or reuse the Entra apps {names}, their service principals, "
        f"client secrets valid {days} days, and the group {GROUP_NAME}, then give "
        f"each principal {WORKSPACE_ROLE} on {ws}? Entra objects cost nothing."
    )
    me = _signed_in_user(ctx)
    tenant = _create(
        ctx, "<tenant-id>", ["az", "account", "show", "--query", "tenantId"]
    )
    group = _find_group(ctx)
    if group:
        ctx.log(f"Group {GROUP_NAME} exists: {group}")
    else:
        group = _create(
            ctx,
            "<group-id>",
            ["az", "ad", "group", "create", "--display-name", GROUP_NAME,
             "--mail-nickname", GROUP_NAME, "--description", GROUP_DESCRIPTION,
             "--query", "id"],
        )  # fmt: skip
    if not _owned(ctx, "group", group, me) and not ctx.dry_run:
        ctx.run(["az", "ad", "group", "owner", "add", "--group", group,
                 "--owner-object-id", me])  # fmt: skip

    stored = read_env_file(env_file) if env_file.is_file() else {}
    values = dict(stored)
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
        has_secret = stored.get(p.keys.client_id_key) == app_id and stored.get(
            p.keys.client_secret_key
        )
        if has_secret:
            ctx.log(f"{env_file} already holds a secret for {p.name}. Keeping it.")
            continue
        # The output is the secret. capture() logs the command, never the output.
        secret = _create(
            ctx,
            "<secret>",
            ["az", "ad", "app", "credential", "reset", "--id", app_id, "--append",
             "--display-name", SECRET_NAME, "--end-date", end_date,
             "--query", "password", "--only-show-errors"],
        )  # fmt: skip
        values[p.keys.client_id_key] = app_id
        values[p.keys.client_secret_key] = secret
    for key in {p.keys.tenant_id_key for p in principals}:
        values[key] = tenant

    if ctx.dry_run:
        ctx.log(f"[dry-run] Would write {sorted(values)} to {env_file} (mode 600)")
    else:
        write_secrets(env_file, values)
        ctx.log(f"Wrote {sorted(values)} to {env_file} (mode 600)")

    for name, sp_id in sp_ids.items():
        ctx.log(f"Workspace role {WORKSPACE_ROLE} for {name}")
        ctx.run(["fab", "acl", "set", ws, "-I", sp_id, "-R", WORKSPACE_ROLE, "-f"])
    ctx.log(
        f"Next: a Fabric admin allows the group {GROUP_NAME} under the tenant "
        "setting 'Service principals can call Fabric public APIs'. "
        "See infra/README.md, Fabric settings."
    )


def _show(ctx: Context, principals: list[RolePrincipal]) -> None:
    env_file = _env_file(principals)
    stored = read_env_file(env_file) if env_file.is_file() else {}
    me = _signed_in_user(ctx)
    group = _find_group(ctx)
    ctx.log(f"Group {GROUP_NAME}: {group or 'missing'}")
    for p in principals:
        app_id = _find_app(ctx, p.name, me)
        if not app_id:
            print(f"{p.role.value}: {p.name} missing")
            continue
        sp_id = _tsv(ctx, ["az", "ad", "sp", "show", "--id", app_id, "--query", "id"])
        expiry = _tsv(ctx, ["az", "ad", "app", "credential", "list", "--id", app_id,
                            "--query", "[].endDateTime"])  # fmt: skip
        in_file = stored.get(p.keys.client_id_key) == app_id and bool(
            stored.get(p.keys.client_secret_key)
        )
        print(
            f"{p.role.value}: {p.name} app {app_id} sp {sp_id or 'missing'} "
            f"secrets expire {expiry.split() or 'none'} "
            f"in {env_file.name}: {'yes' if in_file else 'no'}"
        )
    ctx.run(["fab", "acl", "ls", workspace_path(ctx)], check=False)


def _delete(ctx: Context, principals: list[RolePrincipal]) -> None:
    ws = workspace_path(ctx)
    env_file = _env_file(principals)
    ctx.confirm(
        f"Delete the Entra apps {', '.join(p.name for p in principals)}, the group "
        f"{GROUP_NAME}, their {WORKSPACE_ROLE} roles on {ws} and {env_file}?"
    )
    me = _signed_in_user(ctx)
    for p in principals:
        app_id = _find_app(ctx, p.name, me) or (
            f"<app-id-{p.role.value}>" if ctx.dry_run else ""
        )
        if not app_id:
            ctx.log(f"App {p.name} does not exist.")
            continue
        ctx.run(["fab", "acl", "rm", ws, "-I", app_id, "-f"], check=False)
        ctx.run(["az", "ad", "app", "delete", "--id", app_id])
    group = _find_group(ctx) or ("<group-id>" if ctx.dry_run else "")
    if group and (ctx.dry_run or _owned(ctx, "group", group, me)):
        ctx.run(["az", "ad", "group", "delete", "--group", group])
    elif group:
        ctx.warn(f"Group {GROUP_NAME} ({group}) is not yours. Not deleting it.")
    if ctx.dry_run:
        ctx.log(f"[dry-run] Would remove {env_file}")
    elif env_file.is_file():
        env_file.unlink()
        ctx.log(f"Removed {env_file}")


def principals(ctx: Context, action: str) -> int:
    """Create, show or delete the role principals for Fabric."""
    ctx.require_cmd("az", "fab")
    ctx.require_env("FABRIC_WORKSPACE_NAME")
    found = role_principals(ctx)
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
