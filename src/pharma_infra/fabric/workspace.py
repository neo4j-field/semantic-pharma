"""``pharma-infra fabric workspace``: the workspace and the schema-enabled Lakehouse.

The workspace has no charge of its own. Everything in it runs on the capacity.
``create`` writes the workspace id, the Lakehouse id and the SQL
analytics endpoint to the root ``.env``, each as soon as it exists. So a create
that stops later, on a failed Lakehouse POST or a provisioning endpoint,
leaves the workspace id for the rerun and for ``delete``. It keeps an existing
workspace only when it is on FABRIC_CAPACITY_NAME.

Every call goes to the Fabric REST API through ``FabricItems``, inside
``ctx.read`` or ``ctx.change``, so a dry run logs the REST label and sends
nothing. Only a 404 or a name with no match reads as missing. Any other
failed read raises a ``FabricApiError`` that names the step.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass

from pharma_infra.core.cli import CommandGroup
from pharma_infra.core.context import Context, InfraConfigError, InfraError
from pharma_load.fabric_api import (
    FabricApiError,
    FabricCaseOnlyNameError,
    FabricClient,
    FabricDuplicateNameError,
    FabricNotFoundError,
    Pacing,
)
from pharma_load.fabric_items import (
    CAPACITIES,
    LAKEHOUSES,
    WORKSPACES,
    FabricItems,
    Lakehouse,
    Workspace,
)
from pharma_settings.resources import DEFAULT_NAMES

DEFAULT_LAKEHOUSE = DEFAULT_NAMES.lakehouse
CAPACITY_PLACEHOLDER = "<capacity-id>"
WORKSPACE_PLACEHOLDER = "<workspace-id>"
LAKEHOUSE_PLACEHOLDER = "<lakehouse-id>"
ENDPOINT_PLACEHOLDER = "<sql-endpoint>"
GET_WORKSPACE = "Get Fabric workspace for FABRIC_WORKSPACE_ID"
GET_LAKEHOUSE = "Get Fabric Lakehouse for FABRIC_LAKEHOUSE_ID"
CHECK_WORKSPACE = "Check FABRIC_WORKSPACE_ID and FABRIC_WORKSPACE_NAME."
CHECK_LAKEHOUSE = "Check FABRIC_LAKEHOUSE_ID and FABRIC_LAKEHOUSE_NAME."
SAVED_BY = "Written by pharma-infra fabric workspace create"
_ID_KEYS = frozenset({"id", "workspaceId"})
DELETE_NEEDS_ID = (
    "workspace delete needs FABRIC_WORKSPACE_ID. Get it from the read-only "
    "`pharma-infra fabric workspace show` with `FABRIC_WORKSPACE_ID` empty, "
    "or from the Fabric portal."
)

EPILOG = """\
actions:
  create  Create the workspace on FABRIC_CAPACITY_NAME, then the Lakehouse
          with schemas enabled. Writes FABRIC_WORKSPACE_ID, FABRIC_LAKEHOUSE_ID
          and FABRIC_SQL_ENDPOINT to .env, each as soon as it exists. Safe to
          re-run on an existing workspace.
  show    Print the ids and the SQL analytics endpoint. Writes nothing.
  delete  Delete the workspace FABRIC_WORKSPACE_ID and everything in it,
          including the Lakehouse.

Needs: FABRIC_WORKSPACE_NAME, FABRIC_CAPACITY_NAME (create only)
       FABRIC_WORKSPACE_ID (delete only; create writes it)
       FABRIC_LAKEHOUSE_NAME (default SUPPLY_DEMO)
Run "az login" first. The workspace name must not contain spaces or slashes.
"""


@dataclass(frozen=True)
class FabricIds:
    """The ids ``create`` writes to .env. None of them is secret."""

    workspace_id: str
    lakehouse_id: str
    sql_endpoint: str

    def as_env(self) -> dict[str, str]:
        return {
            "FABRIC_WORKSPACE_ID": self.workspace_id,
            "FABRIC_LAKEHOUSE_ID": self.lakehouse_id,
            "FABRIC_SQL_ENDPOINT": self.sql_endpoint,
        }


def fabric_items(ctx: Context) -> FabricItems:
    """The Fabric item calls. Building them sends nothing.

    Retries and polls wait through ``ctx.sleep``.
    """
    return FabricItems(FabricClient(ctx.azure(), Pacing(sleep=ctx.sleep)))


def find_workspace_id(
    ctx: Context, placeholder: str | None = WORKSPACE_PLACEHOLDER
) -> str | None:
    """The id of the workspace FABRIC_WORKSPACE_NAME names, or None when missing.

    It finds by name even when FABRIC_WORKSPACE_ID is set. A failed read raises.
    A dry run returns ``placeholder``.
    """
    name = ctx.get("FABRIC_WORKSPACE_NAME")

    def call() -> str | None:
        found = fabric_items(ctx).find_workspace(name)
        return None if found is None else found.id

    return ctx.read(f"GET /v1/workspaces # find {name}", call, placeholder)


def _reworded(error: FabricApiError, message: str) -> FabricApiError:
    """A copy of ``error`` saying ``message``, with its type and every attribute."""
    return error.reworded(message)


def _step[T](what: str, call: Callable[[], T]) -> T:
    """``call()``, naming ``what`` in a Fabric error of the same type and status."""
    try:
        return call()
    except FabricApiError as error:
        raise _reworded(error, f"{what} failed: {error}") from error


class NeedsFixError(InfraError):
    """An error the user fixes before a rerun. ``fix`` says how."""

    def __init__(self, problem: str, fix: str) -> None:
        super().__init__(f"{problem} {fix}")
        self.problem = problem
        self.fix = fix


class WorkspaceKeptError(InfraError):
    """The delete step kept the workspace because FABRIC_WORKSPACE_ID names a
    workspace with another name.
    """


@dataclass(frozen=True)
class NameFix:
    """The fixes for a name lookup that finds two items, or only a case-only match."""

    duplicate: str
    case_only: str


# Each fix names a setting create reads to pick the item, keyed by the
# lookup's ``what``. A Fabric capacity cannot be renamed.
NAME_FIXES: Mapping[str, NameFix] = {
    WORKSPACES: NameFix(
        "Set FABRIC_WORKSPACE_ID to the one to use.",
        "Set FABRIC_WORKSPACE_NAME to the exact name, or rename the workspace.",
    ),
    CAPACITIES: NameFix(
        "Set FABRIC_CAPACITY_NAME to a capacity whose name is unique to this sign-in.",
        "Set FABRIC_CAPACITY_NAME to the exact name.",
    ),
    LAKEHOUSES: NameFix(
        "Set FABRIC_LAKEHOUSE_ID to the one to use.",
        "Set FABRIC_LAKEHOUSE_NAME to the exact name, or rename the Lakehouse.",
    ),
}


def _fabric_fix(error: FabricApiError) -> str:
    """The fix that ends ``error``: its name fix, else "Rerun create."."""
    fixes = None
    if isinstance(error, FabricDuplicateNameError | FabricCaseOnlyNameError):
        fixes = NAME_FIXES.get(error.what)
    if fixes is None:
        return "Rerun create."
    duplicate = isinstance(error, FabricDuplicateNameError)
    fix = fixes.duplicate if duplicate else fixes.case_only
    return f"{fix} Then rerun create."


@contextmanager
def _rerun_hint(written: str) -> Iterator[None]:
    """Say what create ``written`` to .env in an error raised in the block.

    A ``NeedsFixError`` ends with its fix, then "Then rerun create.". A name
    lookup that finds two items, or only a case-only match, ends with the
    setting to fix from ``NAME_FIXES``. Any other Fabric or infra error ends
    with "Rerun create.". The error keeps its type, and a Fabric error keeps
    its status and attributes.
    """
    try:
        yield
    except NeedsFixError as error:
        problem = f"{error.problem} {written}"
        raise NeedsFixError(problem, f"{error.fix} Then rerun create.") from error
    except FabricApiError as error:
        message = f"{str(error).rstrip('.')}. {written} {_fabric_fix(error)}"
        raise _reworded(error, message) from error
    except InfraError as error:
        message = f"{str(error).rstrip('.')}. {written} Rerun create."
        raise type(error)(message) from error


def _or_none[T](what: str, call: Callable[[], T]) -> T | None:
    """``call()``, or None when Fabric answers 404. Any other error raises."""
    try:
        return _step(what, call)
    except FabricNotFoundError:
        return None


Mismatch = tuple[str, str, str]


def _mismatch(*fields: Mismatch) -> Mismatch | None:
    """The first ``(key, expected, actual)`` field that differs, or None.

    Ids match in any case. Names must match exactly.
    """
    for key, expected, actual in fields:
        if key in _ID_KEYS:
            same = actual.casefold() == expected.casefold()
        else:
            same = actual == expected
        if not same:
            return key, expected, actual
    return None


def workspace_mismatch(
    found: Workspace, workspace_id: str, name: str
) -> Mismatch | None:
    """The first of id and displayName where ``found`` differs, or None.

    The id matches in any case and the name exactly, as in ``_check``.
    """
    return _mismatch(
        ("id", workspace_id, found.id), ("displayName", name, found.display_name)
    )


def _problem(what: str, mismatch: Mismatch) -> str:
    key, expected, actual = mismatch
    return f"{what}: expected {key} {expected!r}, got {actual!r}"


def _check(what: str, *fields: Mismatch, fix: str | None = None) -> None:
    """Raise on the first ``(key, expected, actual)`` field that differs.

    Ids match in any case. Names must match exactly. With ``fix``, the error
    is a ``NeedsFixError`` that ends with it.
    """
    mismatch = _mismatch(*fields)
    if mismatch is None:
        return
    problem = _problem(what, mismatch)
    if fix is None:
        raise InfraError(problem)
    raise NeedsFixError(f"{problem}.", fix)


def _capacity_id(ctx: Context, items: FabricItems, name: str) -> str:
    """The id of the capacity named ``name``. No match raises."""

    def call() -> str:
        found = _step(f"Find Fabric capacity {name}", lambda: items.find_capacity(name))
        if found is None:
            raise NeedsFixError(
                f"No Fabric capacity named {name!r} is visible to this sign-in.",
                "Check FABRIC_CAPACITY_NAME, "
                "or run pharma-infra fabric capacity create.",
            )
        return found.id

    return ctx.read(f"GET /v1/capacities # find {name}", call, CAPACITY_PLACEHOLDER)


def _on_capacity(ctx: Context, found: Workspace, capacity_id: str) -> None:
    """Raise unless ``found`` is on ``capacity_id``. Ids match in any case."""
    actual = found.capacity_id
    if actual is not None and actual.casefold() == capacity_id.casefold():
        return
    where = "no capacity" if actual is None else f"capacity id {actual}"
    capacity_name = ctx.get("FABRIC_CAPACITY_NAME")
    raise NeedsFixError(
        f"Fabric workspace {found.display_name} is on {where}, not on "
        f"FABRIC_CAPACITY_NAME {capacity_name} ({capacity_id}).",
        "Assign the workspace to that capacity in the Fabric portal, "
        "or set FABRIC_CAPACITY_NAME to the capacity it is on.",
    )


def _workspace_id(
    ctx: Context,
    items: FabricItems,
    placeholder: str | None,
    capacity_id: str | None = None,
) -> str | None:
    """The workspace id, or None when it does not exist.

    It GETs FABRIC_WORKSPACE_ID when that is set, so a workspace this sign-in
    cannot read raises instead of looking absent. With ``capacity_id``, a
    workspace on another capacity raises. A dry run returns ``placeholder``.
    """
    name = ctx.get("FABRIC_WORKSPACE_NAME")
    configured = ctx.get("FABRIC_WORKSPACE_ID")

    def kept(found: Workspace) -> str:
        if capacity_id is not None:
            _on_capacity(ctx, found, capacity_id)
        return found.id

    if not configured:

        def by_name() -> str | None:
            what = f"Find Fabric workspace {name}"
            found = _step(what, lambda: items.find_workspace(name))
            return None if found is None else kept(found)

        return ctx.read(f"GET /v1/workspaces # find {name}", by_name, placeholder)

    def by_id() -> str | None:
        found = _or_none(GET_WORKSPACE, lambda: items.get_workspace(configured))
        if found is None:
            return None
        _check(
            GET_WORKSPACE,
            ("displayName", name, found.display_name),
            fix=CHECK_WORKSPACE,
        )
        return kept(found)

    return ctx.read(f"GET /v1/workspaces/{configured}", by_id, placeholder)


def _lakehouse(ctx: Context, items: FabricItems, workspace_id: str) -> Lakehouse | None:
    """The Lakehouse, or None when it does not exist or on a dry run.

    It GETs FABRIC_LAKEHOUSE_ID when that is set, else matches the name.
    """
    name = ctx.resources.lakehouse
    configured = ctx.get("FABRIC_LAKEHOUSE_ID")
    path = f"/v1/workspaces/{workspace_id}/lakehouses"
    if not configured:

        def by_name() -> Lakehouse | None:
            what = f"Find Fabric Lakehouse {name}"
            return _step(what, lambda: items.find_lakehouse(workspace_id, name))

        return ctx.read(f"GET {path} # find {name}", by_name, None)

    def by_id() -> Lakehouse | None:
        found = _or_none(
            GET_LAKEHOUSE, lambda: items.get_lakehouse(workspace_id, configured)
        )
        if found is not None:
            _check(
                GET_LAKEHOUSE,
                ("workspaceId", workspace_id, found.workspace_id),
                ("displayName", name, found.display_name),
                fix=CHECK_LAKEHOUSE,
            )
        return found

    return ctx.read(f"GET {path}/{configured}", by_id, None)


def _endpoint(lakehouse: Lakehouse) -> str:
    """The SQL endpoint's connection string. An endpoint that is not ready raises."""
    sql = lakehouse.properties.sql_endpoint_properties
    status = "missing" if sql is None else sql.provisioning_status
    if sql is not None and status == "Success" and sql.connection_string:
        return sql.connection_string
    name = lakehouse.display_name
    if status == "Failed":
        raise InfraError(
            f"The SQL endpoint of Lakehouse {name} failed to provision. Check the "
            "Lakehouse in the Fabric portal, then rerun create to write "
            "FABRIC_SQL_ENDPOINT to .env."
        )
    raise InfraError(
        f"The SQL endpoint of Lakehouse {name} is still provisioning: its "
        f"provisioningStatus is {status}. Wait a minute, then rerun "
        "pharma-infra fabric workspace show. "
        "Rerun create to write FABRIC_SQL_ENDPOINT to .env."
    )


def _report(ctx: Context, workspace_id: str, lakehouse: Lakehouse | None) -> FabricIds:
    """Print the ids. Only a dry run has no Lakehouse, and it prints placeholders."""
    if lakehouse is None:
        ids = FabricIds(workspace_id, LAKEHOUSE_PLACEHOLDER, ENDPOINT_PLACEHOLDER)
    else:
        if lakehouse.properties.default_schema is None:
            ctx.warn(
                f"Lakehouse {lakehouse.display_name} reports no defaultSchema, so "
                "schemas are not enabled on it. The loads need a schema-enabled "
                "Lakehouse."
            )
        ids = FabricIds(workspace_id, lakehouse.id, _endpoint(lakehouse))
    for name, value in ids.as_env().items():
        print(f"{name}={value}")
    return ids


STALE_WITH_A_NEW_WORKSPACE = ("FABRIC_LAKEHOUSE_ID", "FABRIC_SQL_ENDPOINT")
NOTHING_WRITTEN = "create wrote nothing to .env."
WORKSPACE_WRITTEN = "create wrote FABRIC_WORKSPACE_ID to .env, not FABRIC_LAKEHOUSE_ID."


FIX_ENV = "Fix .env and rerun create."
FIX_OR_DELETE = (
    "Delete the workspace by hand in the Fabric portal, or fix .env and rerun create."
)


@dataclass(frozen=True)
class CreateTarget:
    """The workspace ``create`` works in. ``created`` is True when its POST made it."""

    id: str
    created: bool


def _create(ctx: Context, items: FabricItems) -> FabricIds:
    """Create what is missing on the capacity, and return the ids.

    Each id goes to .env as soon as its item exists. An error says what this
    create wrote and to rerun it.
    """
    with _rerun_hint(NOTHING_WRITTEN):
        target = _find_or_create_workspace(ctx, items)
    workspace_id = target.id
    # A new workspace id makes the old Lakehouse id and endpoint stale.
    same = ctx.get("FABRIC_WORKSPACE_ID").casefold() == workspace_id.casefold()
    clear = () if same else STALE_WITH_A_NEW_WORKSPACE
    _save_id(ctx, "FABRIC_WORKSPACE_ID", workspace_id, target, clear)
    with _rerun_hint(WORKSPACE_WRITTEN):
        lakehouse = _lakehouse(ctx, items, workspace_id)
        if lakehouse is not None:
            ctx.log(f"Lakehouse {ctx.resources.lakehouse} already exists.")
        else:
            lakehouse = _create_lakehouse(ctx, items, workspace_id)
    # Only a dry run has no Lakehouse here, and it writes nothing.
    lakehouse_id = LAKEHOUSE_PLACEHOLDER if lakehouse is None else lakehouse.id
    _save_id(ctx, "FABRIC_LAKEHOUSE_ID", lakehouse_id, target)
    ids = _report(ctx, workspace_id, lakehouse)
    _save_id(ctx, "FABRIC_SQL_ENDPOINT", ids.sql_endpoint, target)
    return ids


def _find_or_create_workspace(ctx: Context, items: FabricItems) -> CreateTarget:
    """The workspace on the capacity, POSTing it when it is missing."""
    name = ctx.get("FABRIC_WORKSPACE_NAME")
    capacity_name = ctx.get("FABRIC_CAPACITY_NAME")
    capacity_id = _capacity_id(ctx, items, capacity_name)
    found_id = _workspace_id(ctx, items, None, capacity_id)
    if found_id is not None:
        ctx.log(f"Workspace {name} already exists.")
        return CreateTarget(found_id, created=False)
    ctx.confirm(
        f"Create Fabric workspace {name} on capacity {capacity_name}? "
        "It adds no charge beyond the capacity."
    )
    made = ctx.change(
        "POST /v1/workspaces",
        lambda: _step(
            f"Create Fabric workspace {name}",
            lambda: items.create_workspace(name, capacity_id),
        ),
    )
    # A dry run sends no POST and writes nothing, so ``created`` changes no output.
    made_id = WORKSPACE_PLACEHOLDER if made is None else made.id
    return CreateTarget(made_id, created=True)


def _create_lakehouse(
    ctx: Context, items: FabricItems, workspace_id: str
) -> Lakehouse | None:
    """POST the schema-enabled Lakehouse and GET it. A dry run returns None."""
    lakehouse_name = ctx.resources.lakehouse
    path = f"/v1/workspaces/{workspace_id}/lakehouses"
    # The POST and the poll of its 202 both run inside ctx.change.
    item = ctx.change(
        f"POST {path}",
        lambda: _step(
            f"Create Fabric Lakehouse {lakehouse_name}",
            lambda: items.create_lakehouse(workspace_id, lakehouse_name),
        ),
    )
    if item is None:
        return None
    item_id = item.id
    return ctx.read(
        f"GET {path}/{item_id}",
        lambda: _step(
            f"Get new Fabric Lakehouse {lakehouse_name}",
            lambda: items.get_lakehouse(workspace_id, item_id),
        ),
        None,
    )


def _save_id(
    ctx: Context,
    key: str,
    value: str,
    target: CreateTarget,
    clear: tuple[str, ...] = (),
) -> None:
    """Write one id to .env, and set each name in ``clear`` empty in the same write.

    A dry run writes nothing. The workspace exists by now, so a failed write
    names it. Only a workspace this create POSTed gets a delete by hand: a
    reused one may hold real data.
    """
    try:
        ctx.save_env({key: value} | dict.fromkeys(clear, ""), SAVED_BY)
    except (OSError, ValueError) as error:
        # A .env that is not UTF-8 raises a ValueError.
        name = ctx.get("FABRIC_WORKSPACE_NAME")
        fix = FIX_OR_DELETE if target.created else FIX_ENV
        raise InfraError(
            f"Fabric workspace {name} ({target.id}) exists, but writing {key} "
            f"to .env failed: {error}. {fix}"
        ) from error


def _show(ctx: Context, items: FabricItems) -> FabricIds:
    name = ctx.get("FABRIC_WORKSPACE_NAME")
    placeholder = ctx.get("FABRIC_WORKSPACE_ID") or WORKSPACE_PLACEHOLDER
    workspace_id = _workspace_id(ctx, items, placeholder)
    if workspace_id is None:
        raise InfraError(
            f"Fabric workspace {name} does not exist. "
            "Run pharma-infra fabric workspace create."
        )
    lakehouse = _lakehouse(ctx, items, workspace_id)
    if lakehouse is None and not ctx.dry_run:
        print(f"FABRIC_WORKSPACE_ID={workspace_id}")
        raise InfraError(
            f"Fabric Lakehouse {ctx.resources.lakehouse} does not exist in workspace "
            f"{name}. Run pharma-infra fabric workspace create."
        )
    try:
        return _report(ctx, workspace_id, lakehouse)
    except InfraError:
        # Only the SQL endpoint check raises here: still provisioning, failed, or
        # no connection string. The ids are still good.
        if lakehouse is not None:
            print(f"FABRIC_WORKSPACE_ID={workspace_id}")
            print(f"FABRIC_LAKEHOUSE_ID={lakehouse.id}")
        raise


def _delete(ctx: Context, items: FabricItems) -> None:
    """Delete the workspace FABRIC_WORKSPACE_ID, after checking its name.

    It never finds the workspace by name, so an unset id raises before any call.
    Another name raises ``WorkspaceKeptError`` before the question.
    """
    name = ctx.get("FABRIC_WORKSPACE_NAME")
    workspace_id = ctx.get("FABRIC_WORKSPACE_ID")
    if not workspace_id:
        raise InfraConfigError(DELETE_NEEDS_ID)

    def by_id() -> str | None:
        found = _or_none(GET_WORKSPACE, lambda: items.get_workspace(workspace_id))
        if found is None:
            return None
        mismatch = workspace_mismatch(found, workspace_id, name)
        if mismatch is not None:
            # Raised before the confirm, so nobody is asked about a kept workspace.
            problem = _problem(GET_WORKSPACE, mismatch)
            raise WorkspaceKeptError(f"{problem}. {CHECK_WORKSPACE}")
        return found.id

    placeholder: str | None = workspace_id  # A dry run reads nothing.
    found = ctx.read(f"GET /v1/workspaces/{workspace_id}", by_id, placeholder)
    if found is None:
        ctx.log(f"Workspace {name} ({workspace_id}) does not exist. Nothing to delete.")
        return
    # Only FABRIC_LAKEHOUSE_ID says a Lakehouse is in this workspace. No call
    # looks for one, so without the id the question names none.
    lakehouse_id = ctx.get("FABRIC_LAKEHOUSE_ID")
    including = (
        f", including Lakehouse {ctx.resources.lakehouse} ({lakehouse_id})"
        if lakehouse_id
        else ""
    )
    ctx.confirm(
        f"Delete Fabric workspace {name} ({workspace_id}) and every item in "
        f"it{including}?"
    )
    ctx.change(
        f"DELETE /v1/workspaces/{workspace_id}",
        lambda: _step(
            f"Delete Fabric workspace {name}",
            lambda: items.delete_workspace(workspace_id),
        ),
    )


def _verify_workspace(ctx: Context, items: FabricItems) -> None:
    expected = ctx.get("FABRIC_WORKSPACE_ID")
    if not expected:
        raise InfraError(
            "FABRIC_WORKSPACE_ID is not set. Run pharma-infra fabric workspace create."
        )

    def call() -> None:
        found = _step(GET_WORKSPACE, lambda: items.get_workspace(expected))
        name = ctx.get("FABRIC_WORKSPACE_NAME")
        mismatch = workspace_mismatch(found, expected, name)
        if mismatch is not None:
            raise InfraError(_problem(GET_WORKSPACE, mismatch))

    ctx.read(f"GET /v1/workspaces/{expected}", call, None)


def _verify_lakehouse(ctx: Context, items: FabricItems) -> None:
    workspace_id = ctx.get("FABRIC_WORKSPACE_ID")
    expected = ctx.get("FABRIC_LAKEHOUSE_ID")
    if not expected:
        raise InfraError(
            "FABRIC_LAKEHOUSE_ID is not set. Run pharma-infra fabric workspace create."
        )

    def call() -> None:
        found = _step(
            GET_LAKEHOUSE, lambda: items.get_lakehouse(workspace_id, expected)
        )
        _check(
            GET_LAKEHOUSE,
            ("id", expected, found.id),
            ("workspaceId", workspace_id, found.workspace_id),
            ("displayName", ctx.resources.lakehouse, found.display_name),
        )

    path = f"/v1/workspaces/{workspace_id}/lakehouses/{expected}"
    ctx.read(f"GET {path}", call, None)


def verify_workspace_id(ctx: Context) -> None:
    """Check that the configured workspace ID identifies the named workspace."""
    _verify_workspace(ctx, fabric_items(ctx))


def verify_workspace_ids(ctx: Context) -> None:
    """Check the configured IDs against the named workspace and Lakehouse."""
    items = fabric_items(ctx)
    _verify_workspace(ctx, items)
    _verify_lakehouse(ctx, items)


def run(ctx: Context, action: str) -> int:
    """Create, show or delete the workspace and the schema-enabled Lakehouse.

    The workspace has no charge of its own. Everything in it runs on the capacity.
    """
    ctx.require_env("FABRIC_WORKSPACE_NAME")
    ctx.default_env("FABRIC_LAKEHOUSE_NAME", DEFAULT_LAKEHOUSE)
    match action:
        case "create":
            ctx.require_env("FABRIC_CAPACITY_NAME")
            _create(ctx, fabric_items(ctx))
            ctx.log(
                "Next: set the workspace OneLake SAS setting by hand. "
                "See infra/README.md, Fabric settings."
            )
        case "show":
            _show(ctx, fabric_items(ctx))
        case "delete":
            _delete(ctx, fabric_items(ctx))
        case _:
            raise InfraError(f"unknown workspace action {action}")
    return 0


def register(group: CommandGroup) -> None:
    parser = group.command(
        "workspace",
        "manage the workspace and the Lakehouse",
        EPILOG,
        lambda args, ctx: run(ctx, args.action),
    )
    parser.add_argument("action", choices=["create", "show", "delete"])
