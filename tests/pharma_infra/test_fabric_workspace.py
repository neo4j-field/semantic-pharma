"""``pharma-infra fabric workspace`` over recorded Fabric REST responses.

Rules:

- The workspace lookup GETs FABRIC_WORKSPACE_ID when it is set, else lists
  the workspaces and matches FABRIC_WORKSPACE_NAME. The Lakehouse lookup does
  the same with FABRIC_LAKEHOUSE_ID and FABRIC_LAKEHOUSE_NAME. A 404 or no
  match is "not found". Two matches raise. A found item with another name,
  or a Lakehouse in another workspace, raises. Names match exactly. Any other
  failed read raises and names the step.
- ``create`` finds the capacity first, and no match raises before any other
  call. It keeps an existing workspace only when it is on that capacity, ids
  matching in any case. One on another capacity, or on none, raises before
  any POST or write. It POSTs the workspace with ``capacityId`` and the
  Lakehouse with ``creationPayload.enableSchemas``, polling a 202 to done.
  Items that exist are kept with no POST. A rerun with FABRIC_WORKSPACE_ID
  set GETs it and never POSTs another workspace.
- Ids first: ``create`` prints and saves FABRIC_WORKSPACE_ID,
  FABRIC_LAKEHOUSE_ID and FABRIC_SQL_ENDPOINT, each as soon as it exists: the
  workspace id before any Lakehouse call, the Lakehouse id after its POST and
  GET, the endpoint once it is ready. A new workspace id clears the old
  Lakehouse id and endpoint in the same write. It never writes a placeholder
  or "None". A failed step says what create wrote to .env and to rerun
  create. Two items with a name, or only a case-only match, also name the
  setting create reads to pick one. A failed .env write names the workspace.
  It offers a delete by hand only for a workspace this create POSTed, never
  for one it reused.
- A Lakehouse with no ``defaultSchema`` warns. A SQL endpoint that is not
  ready raises with a hint to rerun ``show``, and ``create`` for the endpoint.
- ``show`` prints the ids and writes nothing. A missing Lakehouse raises
  after it prints the workspace id.
- ``delete`` needs FABRIC_WORKSPACE_ID and not FABRIC_LAKEHOUSE_ID. With no
  workspace id it raises a config error and sends nothing. It GETs the id,
  checks the name, asks with the id, then DELETEs. A 404 logs the id and returns.
- ``verify_workspace_id(s)`` compare ``id``, ``displayName`` and
  ``workspaceId`` with the settings and raise on a difference.
- A dry run sends no request and logs each REST label. No action runs ``fab``.
"""

from __future__ import annotations

import inspect
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

import pytest

from pharma_infra import cli
from pharma_infra.core.context import Completed, Context, InfraConfigError, InfraError
from pharma_infra.fabric import workspace
from pharma_load.azure_auth import AzureAuth
from pharma_load.fabric_api import (
    FabricApiError,
    FabricCaseOnlyNameError,
    FabricClient,
    FabricDuplicateNameError,
    FabricNotFoundError,
    Pacing,
)
from pharma_load.fabric_items import FabricItems, Workspace
from pharma_settings import read_env_file, update_env

from ..azure_replay import Fixture, ReplayTransport, StaticCredential
from ..pharma_load.fabric_replay import (
    BASE,
    LH,
    OP_URL,
    WS,
    WS2,
    body,
    error_fx,
    fx,
    sent,
)
from .conftest import Asker, ContextFactory

CAP = "22222222-2222-4222-8222-222222222222"
# F8 Capacity in capacities_list.
OTHER_CAP = "22222222-2222-4222-8222-333333333333"
ENDPOINT = "11111111.datawarehouse.fabric.microsoft.com"
NAMES = {
    "FABRIC_WORKSPACE_NAME": "example-ws",
    "FABRIC_LAKEHOUSE_NAME": "example_lh",
    "FABRIC_CAPACITY_NAME": "F4 Capacity",
}
IDS = {**NAMES, "FABRIC_WORKSPACE_ID": WS, "FABRIC_LAKEHOUSE_ID": LH}
WORKSPACES = f"{BASE}/workspaces"
LAKEHOUSES = f"{WORKSPACES}/{WS}/lakehouses"
EMPTY = {"value": []}
# Both pages of the workspace list. Page 1 holds example-ws.
LISTED = ("workspaces_list", "workspaces_list_page2")
SAVED = {
    "FABRIC_WORKSPACE_ID": WS,
    "FABRIC_LAKEHOUSE_ID": LH,
    "FABRIC_SQL_ENDPOINT": ENDPOINT,
}
NEEDS_ID = (
    "workspace delete needs FABRIC_WORKSPACE_ID. Get it from the read-only "
    "`pharma-infra fabric workspace show` with `FABRIC_WORKSPACE_ID` empty, "
    "or from the Fabric portal."
)
READ_ERRORS = pytest.mark.parametrize(
    ("status", "code"), [(403, "InsufficientScopes"), (500, "InternalError")]
)
NOTHING_WRITTEN = "create wrote nothing to .env. Rerun create."
WORKSPACE_WRITTEN = (
    "create wrote FABRIC_WORKSPACE_ID to .env, not FABRIC_LAKEHOUSE_ID. Rerun create."
)
PROVISIONING = (
    "The SQL endpoint of Lakehouse example_lh is still provisioning: its "
    "provisioningStatus is InProgress. Wait a minute, then rerun "
    "pharma-infra fabric workspace show. "
    "Rerun create to write FABRIC_SQL_ENDPOINT to .env."
)
# The fix steps for a configured id that names another item.
CHECK_WORKSPACE = "Check FABRIC_WORKSPACE_ID and FABRIC_WORKSPACE_NAME."
CHECK_LAKEHOUSE = "Check FABRIC_LAKEHOUSE_ID and FABRIC_LAKEHOUSE_NAME."


def over(
    make_ctx: ContextFactory, env: Mapping[str, str], *fixtures: Fixture | str
) -> tuple[Context, ReplayTransport]:
    transport = ReplayTransport([fx(f) if isinstance(f, str) else f for f in fixtures])
    return make_ctx(
        dict(env), azure=AzureAuth(StaticCredential(), transport)
    ), transport


def printed(capsys: pytest.CaptureFixture[str]) -> tuple[list[str], str]:
    out, err = capsys.readouterr()
    return out.splitlines(), err


def labels(err: str) -> list[str]:
    return [s.removeprefix("+ ") for s in err.splitlines() if s.startswith("+ ")]


def changed(name: str, **fields: object) -> Fixture:
    """The fixture with some top-level fields of its body changed."""
    got = fx(name).response.body
    assert isinstance(got, dict)
    return fx(name, body={**got, **fields})


def listed_on(capacity: str) -> Fixture:
    """Page 1 of the workspace list, with example-ws on ``capacity``."""
    got = fx("workspaces_list").response.body
    assert isinstance(got, dict)
    listed = got["value"]
    assert isinstance(listed, list)
    assert isinstance(listed[0], dict)
    moved = {**listed[0], "capacityId": capacity}
    return changed("workspaces_list", value=[moved, *listed[1:]])


def fabric_saved(tmp_path: Path) -> dict[str, str]:
    """The FABRIC_ names set in tmp_path/.env, or none when there is no file.

    A name set empty is cleared, so it is left out.
    """
    env_file = tmp_path / ".env"
    if not env_file.exists():
        return {}
    saved = read_env_file(env_file)
    return {k: v for k, v in saved.items() if k.startswith("FABRIC_") and v}


def at(fixture: Fixture, url: str) -> Fixture:
    """The fixture, answering ``url`` instead of its recorded URL."""
    request = fixture.request.model_copy(update={"url": url})
    return fixture.model_copy(update={"request": request})


@pytest.fixture
def no_retry(monkeypatch: pytest.MonkeyPatch) -> None:
    """Build the Fabric client with no retries, so a 500 raises at once."""
    monkeypatch.setattr(
        workspace,
        "FabricClient",
        lambda auth, _pacing: FabricClient(auth, Pacing(retry_total=0)),
    )


# create


def test_create_makes_the_workspace_and_the_lakehouse(
    make_ctx: ContextFactory, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    ctx, transport = over(
        make_ctx,
        NAMES,
        "capacities_list",
        fx("workspaces_list", body=EMPTY),
        "workspace_create",
        fx("lakehouses_list", body=EMPTY),
        "lakehouse_create_202",
        "operation_succeeded",
        "lakehouse_create_result",
        "lakehouse_get",
    )
    assert workspace.run(ctx, "create") == 0
    assert sent(transport) == [
        f"GET {BASE}/capacities",
        f"GET {WORKSPACES}",
        f"POST {WORKSPACES}",
        f"GET {LAKEHOUSES}",
        f"POST {LAKEHOUSES}",
        f"GET {OP_URL}",
        f"GET {OP_URL}/result",
        f"GET {LAKEHOUSES}/{LH}",
    ]
    assert body(transport, 2) == {"displayName": "example-ws", "capacityId": CAP}
    assert body(transport, 4) == {
        "displayName": "example_lh",
        "creationPayload": {"enableSchemas": True},
    }
    out, err = printed(capsys)
    assert out == [f"{name}={value}" for name, value in SAVED.items()]
    assert "Confirmed by --yes: Create Fabric workspace example-ws" in err
    assert "WARN" not in err
    saved = read_env_file(tmp_path / ".env")
    assert {name: saved[name] for name in SAVED} == SAVED
    transport.assert_all_used()


def test_create_polls_the_lakehouse_202_to_done(make_ctx: ContextFactory) -> None:
    ctx, transport = over(
        make_ctx,
        {**NAMES, "FABRIC_WORKSPACE_ID": WS},
        "capacities_list",
        "workspace_get",
        fx("lakehouses_list", body=EMPTY),
        "lakehouse_create_202",
        "operation_running",
        "operation_succeeded",
        "lakehouse_create_result",
        "lakehouse_get",
    )
    waits: list[float] = []
    ctx.sleep = waits.append
    assert workspace.run(ctx, "create") == 0
    assert sent(transport)[3:7] == [
        f"POST {LAKEHOUSES}",
        f"GET {OP_URL}",
        f"GET {OP_URL}",
        f"GET {OP_URL}/result",
    ]
    assert waits == [30.0, 20.0]
    transport.assert_all_used()


@pytest.mark.parametrize(
    ("env", "reads"),
    [
        (IDS, ["workspace_get", "lakehouse_get"]),
        (NAMES, [*LISTED, "lakehouses_list"]),
    ],
    ids=["by-id", "by-name"],
)
def test_create_keeps_what_exists(
    make_ctx: ContextFactory,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
    env: Mapping[str, str],
    reads: Sequence[str],
) -> None:
    ctx, transport = over(make_ctx, env, "capacities_list", *reads)
    assert workspace.run(ctx, "create") == 0
    assert all(line.startswith("GET ") for line in sent(transport))
    out, err = printed(capsys)
    assert "Workspace example-ws already exists." in err
    assert "Lakehouse example_lh already exists." in err
    assert out == [f"{name}={value}" for name, value in SAVED.items()]
    saved = read_env_file(tmp_path / ".env")
    assert {name: saved[name] for name in SAVED} == SAVED
    transport.assert_all_used()


def test_create_with_no_capacity_raises_and_writes_nothing(
    make_ctx: ContextFactory, tmp_path: Path
) -> None:
    ctx, transport = over(make_ctx, NAMES, fx("capacities_list", body=EMPTY))
    with pytest.raises(InfraError) as excinfo:
        workspace.run(ctx, "create")
    assert str(excinfo.value) == (
        "No Fabric capacity named 'F4 Capacity' is visible to this sign-in. "
        "create wrote nothing to .env. Check FABRIC_CAPACITY_NAME, or run "
        "pharma-infra fabric capacity create. Then rerun create."
    )
    assert sent(transport) == [f"GET {BASE}/capacities"]
    assert not (tmp_path / ".env").exists()


def from_cli(
    make_ctx: ContextFactory, argv: Sequence[str], *fixtures: Fixture | str
) -> tuple[int, ReplayTransport]:
    """Run ``pharma-infra`` with NAMES and ``argv``, plus the ids in tmp_path/.env."""
    transport = ReplayTransport([fx(f) if isinstance(f, str) else f for f in fixtures])

    def make(*, dry_run: bool, assume_yes: bool) -> Context:
        auth = AzureAuth(StaticCredential(), transport)
        return make_ctx(dict(NAMES), dry_run=dry_run, assume_yes=assume_yes, azure=auth)

    return cli.main(argv, make), transport


CREATE = ["fabric", "workspace", "create", "--yes"]
# A create on a fresh tenant whose new SQL endpoint is still provisioning.
FIRST_CREATE = (
    "capacities_list",
    fx("workspaces_list", body=EMPTY),
    "workspace_create",
    fx("lakehouses_list", body=EMPTY),
    "lakehouse_create_202",
    "operation_succeeded",
    "lakehouse_create_result",
    "lakehouse_get_provisioning",
)


def test_a_first_create_saves_the_ids_before_the_endpoint_check(
    make_ctx: ContextFactory, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    env_file = tmp_path / ".env"
    code, transport = from_cli(make_ctx, CREATE, *FIRST_CREATE)
    assert code == 1
    assert re.search(r"InProgress.*rerun.*show", printed(capsys)[1])
    transport.assert_all_used()
    saved = read_env_file(env_file)
    assert (saved["FABRIC_WORKSPACE_ID"], saved["FABRIC_LAKEHOUSE_ID"]) == (WS, LH)
    assert not saved.get("FABRIC_SQL_ENDPOINT")
    assert "None" not in env_file.read_text()
    # The rerun GETs both saved ids, then writes the endpoint.
    reads = ("capacities_list", "workspace_get", "lakehouse_get")
    code, transport = from_cli(make_ctx, CREATE, *reads)
    assert code == 0
    assert sent(transport)[1:] == [f"GET {WORKSPACES}/{WS}", f"GET {LAKEHOUSES}/{LH}"]
    saved = read_env_file(env_file)
    assert {name: saved[name] for name in SAVED} == SAVED
    assert "None" not in env_file.read_text()


def test_a_delete_after_a_failed_first_create_finds_the_id(
    make_ctx: ContextFactory,
) -> None:
    assert from_cli(make_ctx, CREATE, *FIRST_CREATE)[0] == 1
    delete = ["fabric", "workspace", "delete", "--yes"]
    code, transport = from_cli(make_ctx, delete, "workspace_get", "workspace_delete")
    assert code == 0
    assert sent(transport) == [f"GET {WORKSPACES}/{WS}", f"DELETE {WORKSPACES}/{WS}"]


def test_a_first_create_pins_the_provisioning_hint(
    make_ctx: ContextFactory, capsys: pytest.CaptureFixture[str]
) -> None:
    assert from_cli(make_ctx, CREATE, *FIRST_CREATE)[0] == 1
    assert printed(capsys)[1].splitlines()[-1] == f"ERROR: {PROVISIONING}"


# Through the workspace POST: no id exists yet.
BEFORE_WORKSPACE = ["capacities_list", fx("workspaces_list", body=EMPTY)]
# Through the empty Lakehouse list: the new workspace exists, no Lakehouse yet.
BEFORE_LAKEHOUSE = [
    *BEFORE_WORKSPACE,
    "workspace_create",
    fx("lakehouses_list", body=EMPTY),
]
LAKEHOUSE_POSTED = [
    "lakehouse_create_202",
    "operation_succeeded",
    "lakehouse_create_result",
]


@pytest.mark.parametrize(
    ("before", "failing", "saved", "hint"),
    [
        (BEFORE_WORKSPACE, "workspace_create", {}, NOTHING_WRITTEN),
        (
            BEFORE_LAKEHOUSE,
            "lakehouse_create_202",
            {"FABRIC_WORKSPACE_ID": WS},
            WORKSPACE_WRITTEN,
        ),
        (
            [*BEFORE_LAKEHOUSE, *LAKEHOUSE_POSTED],
            "lakehouse_get",
            {"FABRIC_WORKSPACE_ID": WS},
            WORKSPACE_WRITTEN,
        ),
    ],
    ids=["workspace-post", "lakehouse-post", "lakehouse-get"],
)
@pytest.mark.parametrize(
    ("status", "code"), [(400, "InvalidInput"), (500, "InternalError")]
)
@pytest.mark.usefixtures("no_retry")
def test_a_failed_create_step_saves_only_what_exists(  # noqa: PLR0913, PLR0917
    make_ctx: ContextFactory,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
    before: Sequence[Fixture | str],
    failing: str,
    saved: Mapping[str, str],
    hint: str,
    status: int,
    code: str,
) -> None:
    fixtures = [*before, error_fx(failing, status, code)]
    exit_code, transport = from_cli(make_ctx, CREATE, *fixtures)
    assert exit_code == 1
    assert len(sent(transport)) == len(fixtures)
    transport.assert_all_used()
    assert fabric_saved(tmp_path) == saved
    assert "None" not in ((tmp_path / ".env").read_text() if saved else "")
    error = printed(capsys)[1].splitlines()[-1]
    assert error.startswith("ERROR: ")
    assert error.endswith(f"{status}: {code}: no. {hint}")


@pytest.mark.usefixtures("no_retry")
def test_a_failed_lakehouse_post_sends_and_saves_only_the_workspace(
    make_ctx: ContextFactory, tmp_path: Path
) -> None:
    failing = error_fx("lakehouse_create_202", 500, "InternalError")
    exit_code, transport = from_cli(make_ctx, CREATE, *BEFORE_LAKEHOUSE, failing)
    assert exit_code == 1
    assert sent(transport) == [
        f"GET {BASE}/capacities",
        f"GET {WORKSPACES}",
        f"POST {WORKSPACES}",
        f"GET {LAKEHOUSES}",
        f"POST {LAKEHOUSES}",
    ]
    assert fabric_saved(tmp_path) == {"FABRIC_WORKSPACE_ID": WS}


@pytest.mark.usefixtures("no_retry")
def test_a_new_workspace_clears_the_stale_lakehouse_id_and_endpoint(
    make_ctx: ContextFactory, tmp_path: Path
) -> None:
    env_file = tmp_path / ".env"
    old_lh = "33333333-3333-4333-8333-444444444444"
    old_endpoint = "old.datawarehouse.fabric.microsoft.com"
    env_file.write_text(
        f"FABRIC_WORKSPACE_ID={WS2}\nFABRIC_LAKEHOUSE_ID={old_lh}\n"
        f"FABRIC_SQL_ENDPOINT={old_endpoint}\n"
    )
    gone = at(
        error_fx("workspace_get", 404, "WorkspaceNotFound"), f"{WORKSPACES}/{WS2}"
    )
    failing = error_fx("lakehouse_create_202", 500, "InternalError")
    reads = [fx("lakehouses_list", body=EMPTY), failing]
    exit_code, transport = from_cli(
        make_ctx, CREATE, "capacities_list", gone, "workspace_create", *reads
    )
    assert exit_code == 1
    # The Lakehouse lookup goes by name: the old Lakehouse id is gone by then.
    assert sent(transport) == [
        f"GET {BASE}/capacities",
        f"GET {WORKSPACES}/{WS2}",
        f"POST {WORKSPACES}",
        f"GET {LAKEHOUSES}",
        f"POST {LAKEHOUSES}",
    ]
    assert fabric_saved(tmp_path) == {"FABRIC_WORKSPACE_ID": WS}
    text = env_file.read_text()
    assert old_lh not in text
    assert old_endpoint not in text


def refuse_env_write(monkeypatch: pytest.MonkeyPatch, key: str) -> None:
    """Make each .env write that sets ``key`` to a value raise OSError.

    Other writes go on, including one that only clears ``key``.
    """

    def refuse(values: Mapping[str, str], path: Path | None = None, **kw: str) -> Path:
        if values.get(key):
            raise OSError("disk full")
        return update_env(values, path, **kw)

    monkeypatch.setattr("pharma_infra.core.context.update_env", refuse)


def env_left(tmp_path: Path) -> dict[str, str]:
    """Every name in tmp_path/.env, empty ones included. No file reads as none.

    These tests seed no .env, so a name is in it only when create wrote it.
    """
    env_file = tmp_path / ".env"
    return read_env_file(env_file) if env_file.exists() else {}


CREATED_THEN_LAKEHOUSE = [*BEFORE_LAKEHOUSE, *LAKEHOUSE_POSTED, "lakehouse_get"]
# The new workspace's write clears the Lakehouse id and endpoint it makes stale.
CLEARED = {
    "FABRIC_WORKSPACE_ID": WS,
    "FABRIC_LAKEHOUSE_ID": "",
    "FABRIC_SQL_ENDPOINT": "",
}


@pytest.mark.parametrize(
    ("key", "fixtures", "left"),
    [
        ("FABRIC_WORKSPACE_ID", [*BEFORE_WORKSPACE, "workspace_create"], {}),
        ("FABRIC_LAKEHOUSE_ID", CREATED_THEN_LAKEHOUSE, CLEARED),
    ],
)
def test_a_failed_env_write_names_the_workspace(  # noqa: PLR0913, PLR0917
    make_ctx: ContextFactory,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    key: str,
    fixtures: Sequence[Fixture | str],
    left: Mapping[str, str],
) -> None:
    refuse_env_write(monkeypatch, key)
    ctx, transport = over(make_ctx, NAMES, *fixtures)
    with pytest.raises(InfraError) as excinfo:
        workspace.run(ctx, "create")
    assert str(excinfo.value) == (
        f"Fabric workspace example-ws ({WS}) exists, but writing {key} "
        "to .env failed: disk full. Delete the workspace by hand in the Fabric "
        "portal, or fix .env and rerun create."
    )
    assert f"POST {WORKSPACES}" in sent(transport)
    # The failed id is not in .env, and nothing after it was written.
    assert env_left(tmp_path) == left
    transport.assert_all_used()


@pytest.mark.parametrize(
    ("key", "env", "fixtures", "left"),
    [
        ("FABRIC_WORKSPACE_ID", NAMES, ["capacities_list", *LISTED], {}),
        (
            "FABRIC_WORKSPACE_ID",
            {**NAMES, "FABRIC_WORKSPACE_ID": WS},
            ["capacities_list", "workspace_get"],
            {},
        ),
        (
            "FABRIC_LAKEHOUSE_ID",
            IDS,
            ["capacities_list", "workspace_get", "lakehouse_get"],
            {"FABRIC_WORKSPACE_ID": WS},
        ),
    ],
    ids=["workspace-by-name", "workspace-by-id", "lakehouse"],
)
def test_a_failed_env_write_on_a_reused_workspace_offers_no_delete(  # noqa: PLR0913, PLR0917
    make_ctx: ContextFactory,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    key: str,
    env: Mapping[str, str],
    fixtures: Sequence[Fixture | str],
    left: Mapping[str, str],
) -> None:
    refuse_env_write(monkeypatch, key)
    ctx, transport = over(make_ctx, env, *fixtures)
    with pytest.raises(InfraError) as excinfo:
        workspace.run(ctx, "create")
    message = str(excinfo.value)
    assert message == (
        f"Fabric workspace example-ws ({WS}) exists, but writing {key} "
        "to .env failed: disk full. Fix .env and rerun create."
    )
    assert "delete" not in message.casefold()
    assert all(line.startswith("GET ") for line in sent(transport))
    # The failed id is not in .env, and nothing after it was written.
    assert env_left(tmp_path) == left
    transport.assert_all_used()


def test_a_failed_lakehouse_id_write_after_a_reused_workspace_offers_no_delete(
    make_ctx: ContextFactory, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    # The workspace is found by its id. The Lakehouse is new: create POSTs it.
    refuse_env_write(monkeypatch, "FABRIC_LAKEHOUSE_ID")
    env = {**NAMES, "FABRIC_WORKSPACE_ID": WS}
    reads = ["workspace_get", fx("lakehouses_list", body=EMPTY)]
    ctx, transport = over(
        make_ctx, env, "capacities_list", *reads, *LAKEHOUSE_POSTED, "lakehouse_get"
    )
    with pytest.raises(InfraError) as excinfo:
        workspace.run(ctx, "create")
    message = str(excinfo.value)
    assert message == (
        f"Fabric workspace example-ws ({WS}) exists, but writing "
        "FABRIC_LAKEHOUSE_ID to .env failed: disk full. Fix .env and rerun create."
    )
    assert "delete" not in message.casefold()
    assert sent(transport) == [
        f"GET {BASE}/capacities",
        f"GET {WORKSPACES}/{WS}",
        f"GET {LAKEHOUSES}",
        f"POST {LAKEHOUSES}",
        f"GET {OP_URL}",
        f"GET {OP_URL}/result",
        f"GET {LAKEHOUSES}/{LH}",
    ]
    assert env_left(tmp_path) == {"FABRIC_WORKSPACE_ID": WS}
    transport.assert_all_used()


@pytest.mark.parametrize(
    ("fixtures", "fix"),
    [
        (
            CREATED_THEN_LAKEHOUSE,
            "Delete the workspace by hand in the Fabric portal, or fix .env and "
            "rerun create.",
        ),
        (["capacities_list", *LISTED, "lakehouses_list"], "Fix .env and rerun create."),
    ],
    ids=["created", "reused"],
)
def test_a_failed_endpoint_write_exits_with_a_clean_error(
    make_ctx: ContextFactory,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    fixtures: Sequence[Fixture | str],
    fix: str,
) -> None:
    refuse_env_write(monkeypatch, "FABRIC_SQL_ENDPOINT")
    code, transport = from_cli(make_ctx, CREATE, *fixtures)
    assert code == 1
    err = printed(capsys)[1]
    assert "Traceback" not in err
    assert err.splitlines()[-1] == (
        f"ERROR: Fabric workspace example-ws ({WS}) exists, but writing "
        f"FABRIC_SQL_ENDPOINT to .env failed: disk full. {fix}"
    )
    transport.assert_all_used()


def test_an_env_file_that_is_not_utf8_exits_with_a_clean_error(
    make_ctx: ContextFactory,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    real = FabricItems.create_workspace

    def create_then_corrupt(
        items: FabricItems, name: str, capacity_id: str
    ) -> Workspace:
        made = real(items, name, capacity_id)
        (tmp_path / ".env").write_bytes(b"\xff\xfe\x00")
        return made

    monkeypatch.setattr(FabricItems, "create_workspace", create_then_corrupt)
    code, transport = from_cli(make_ctx, CREATE, *BEFORE_WORKSPACE, "workspace_create")
    assert code == 1
    err = printed(capsys)[1]
    assert "Traceback" not in err
    error = err.splitlines()[-1]
    assert error.startswith(
        f"ERROR: Fabric workspace example-ws ({WS}) exists, but writing "
        "FABRIC_WORKSPACE_ID to .env failed: 'utf-8' codec can't decode"
    )
    assert error.endswith(
        "Delete the workspace by hand in the Fabric portal, or fix .env and "
        "rerun create."
    )
    transport.assert_all_used()


def test_a_workspace_id_in_another_case_clears_nothing(
    make_ctx: ContextFactory, tmp_path: Path
) -> None:
    # Fabric answers with a lower-case id. The setting holds it upper case.
    ws = "aaaaaaaa-1111-4111-8111-bbbbbbbbbbbb"
    env = {**IDS, "FABRIC_WORKSPACE_ID": ws.upper()}
    found = at(changed("workspace_get", id=ws), f"{WORKSPACES}/{ws.upper()}")
    lakehouse_url = f"{WORKSPACES}/{ws}/lakehouses/{LH}"
    lakehouse = at(changed("lakehouse_get", workspaceId=ws), lakehouse_url)
    ctx, transport = over(make_ctx, env, "capacities_list", found, lakehouse)
    assert workspace.run(ctx, "create") == 0
    # The workspace was reused, and FABRIC_LAKEHOUSE_ID was not cleared, so the
    # lookup GETs it and never lists by name.
    assert sent(transport) == [
        f"GET {BASE}/capacities",
        f"GET {WORKSPACES}/{ws.upper()}",
        f"GET {lakehouse_url}",
    ]
    assert fabric_saved(tmp_path) == {**SAVED, "FABRIC_WORKSPACE_ID": ws}
    transport.assert_all_used()


def test_a_rerun_with_the_workspace_id_reuses_it_and_posts_the_lakehouse(
    make_ctx: ContextFactory, tmp_path: Path
) -> None:
    env = {**NAMES, "FABRIC_WORKSPACE_ID": WS}
    reads = ["workspace_get", fx("lakehouses_list", body=EMPTY)]
    ctx, transport = over(
        make_ctx, env, "capacities_list", *reads, *LAKEHOUSE_POSTED, "lakehouse_get"
    )
    assert workspace.run(ctx, "create") == 0
    assert sent(transport) == [
        f"GET {BASE}/capacities",
        f"GET {WORKSPACES}/{WS}",
        f"GET {LAKEHOUSES}",
        f"POST {LAKEHOUSES}",
        f"GET {OP_URL}",
        f"GET {OP_URL}/result",
        f"GET {LAKEHOUSES}/{LH}",
    ]
    assert fabric_saved(tmp_path) == SAVED
    transport.assert_all_used()


def test_delete_needs_no_lakehouse_id(
    make_ctx: ContextFactory, capsys: pytest.CaptureFixture[str]
) -> None:
    env = {"FABRIC_WORKSPACE_ID": WS, "FABRIC_WORKSPACE_NAME": "example-ws"}
    transport = ReplayTransport([fx("workspace_get"), fx("workspace_delete")])

    def make(*, dry_run: bool, assume_yes: bool) -> Context:
        auth = AzureAuth(StaticCredential(), transport)
        return make_ctx(dict(env), dry_run=dry_run, assume_yes=assume_yes, azure=auth)

    delete = ["fabric", "workspace", "delete", "--yes"]
    assert cli.main(delete, make) == 0, printed(capsys)[1]
    assert sent(transport) == [f"GET {WORKSPACES}/{WS}", f"DELETE {WORKSPACES}/{WS}"]


def test_the_epilog_says_delete_needs_the_workspace_id() -> None:
    assert "FABRIC_WORKSPACE_ID (delete only; create writes it)" in workspace.EPILOG


@pytest.mark.parametrize(
    ("env", "reads", "actual"),
    [
        (
            IDS,
            [changed("workspace_get", capacityId=OTHER_CAP)],
            f"capacity id {OTHER_CAP}",
        ),
        (IDS, [changed("workspace_get", capacityId=None)], "no capacity"),
        (
            NAMES,
            [listed_on(OTHER_CAP), "workspaces_list_page2"],
            f"capacity id {OTHER_CAP}",
        ),
    ],
    ids=["other-by-id", "none-by-id", "other-by-name"],
)
def test_create_refuses_a_workspace_on_another_capacity(
    make_ctx: ContextFactory,
    tmp_path: Path,
    env: Mapping[str, str],
    reads: Sequence[Fixture | str],
    actual: str,
) -> None:
    ctx, transport = over(make_ctx, env, "capacities_list", *reads)
    with pytest.raises(InfraError) as excinfo:
        workspace.run(ctx, "create")
    assert str(excinfo.value) == (
        f"Fabric workspace example-ws is on {actual}, "
        f"not on FABRIC_CAPACITY_NAME F4 Capacity ({CAP}). "
        "create wrote nothing to .env. Assign the workspace to that capacity in "
        "the Fabric portal, or set FABRIC_CAPACITY_NAME to the capacity it is on. "
        "Then rerun create."
    )
    assert all(line.startswith("GET ") for line in sent(transport))
    assert not (tmp_path / ".env").exists()
    transport.assert_all_used()


def test_create_matches_the_capacity_id_in_any_case(make_ctx: ContextFactory) -> None:
    cap = "abcdef22-2222-4222-8222-222222222222"
    got = fx("capacities_list").response.body
    assert isinstance(got, dict)
    listed = got["value"]
    assert isinstance(listed, list)
    assert isinstance(listed[0], dict)
    capacities = changed("capacities_list", value=[{**listed[0], "id": cap}])
    reads = [changed("workspace_get", capacityId=cap.upper()), "lakehouse_get"]
    ctx, transport = over(make_ctx, IDS, capacities, *reads)
    assert workspace.run(ctx, "create") == 0
    assert all(line.startswith("GET ") for line in sent(transport))
    transport.assert_all_used()


def renamed(name: str, index: int, display_name: str) -> Fixture:
    """The list fixture with item ``index`` renamed to ``display_name``."""
    got = fx(name).response.body
    assert isinstance(got, dict)
    listed = got["value"]
    assert isinstance(listed, list)
    item = listed[index]
    assert isinstance(item, dict)
    moved = {**item, "displayName": display_name}
    return changed(name, value=[*listed[:index], moved, *listed[index + 1 :]])


CASE_ONLY = (
    "Find Fabric workspace Example-WS failed: no workspaces named exactly "
    "'Example-WS'; 'example-ws' differs only in case. "
    "create wrote nothing to .env. "
    "Set FABRIC_WORKSPACE_NAME to the exact name, or rename the workspace. "
    "Then rerun create."
)


@dataclass(frozen=True)
class Unsettled:
    """A create whose name lookup finds two items, or only a case-only match.

    ``detail`` is the error's (what, name, count or case_matches), and
    ``saved`` is what .env holds after.
    """

    env: Mapping[str, str]
    fixtures: Sequence[Fixture | str]
    error: type[FabricDuplicateNameError | FabricCaseOnlyNameError]
    message: str
    detail: tuple[str, str, object]
    saved: Mapping[str, str]


UNSETTLED_NAMES = [
    pytest.param(
        Unsettled(
            {**NAMES, "FABRIC_WORKSPACE_NAME": "dup-ws"},
            ["capacities_list", *LISTED],
            FabricDuplicateNameError,
            "Find Fabric workspace dup-ws failed: 2 workspaces named 'dup-ws'. "
            "create wrote nothing to .env. "
            "Set FABRIC_WORKSPACE_ID to the one to use. Then rerun create.",
            ("workspaces", "dup-ws", 2),
            {},
        ),
        id="workspace-duplicate",
    ),
    pytest.param(
        Unsettled(
            {**NAMES, "FABRIC_WORKSPACE_NAME": "Example-WS"},
            ["capacities_list", *LISTED],
            FabricCaseOnlyNameError,
            CASE_ONLY,
            ("workspaces", "Example-WS", ("example-ws",)),
            {},
        ),
        id="workspace-case-only",
    ),
    pytest.param(
        Unsettled(
            NAMES,
            [renamed("capacities_list", 1, "F4 Capacity")],
            FabricDuplicateNameError,
            "Find Fabric capacity F4 Capacity failed: 2 capacities named "
            "'F4 Capacity'. create wrote nothing to .env. Set FABRIC_CAPACITY_NAME "
            "to a capacity whose name is unique to this sign-in. Then rerun create.",
            ("capacities", "F4 Capacity", 2),
            {},
        ),
        id="capacity-duplicate",
    ),
    pytest.param(
        Unsettled(
            {**NAMES, "FABRIC_CAPACITY_NAME": "f4 capacity"},
            ["capacities_list"],
            FabricCaseOnlyNameError,
            "Find Fabric capacity f4 capacity failed: no capacities named exactly "
            "'f4 capacity'; 'F4 Capacity' differs only in case. "
            "create wrote nothing to .env. "
            "Set FABRIC_CAPACITY_NAME to the exact name. Then rerun create.",
            ("capacities", "f4 capacity", ("F4 Capacity",)),
            {},
        ),
        id="capacity-case-only",
    ),
    pytest.param(
        Unsettled(
            NAMES,
            ["capacities_list", *LISTED, renamed("lakehouses_list", 1, "example_lh")],
            FabricDuplicateNameError,
            "Find Fabric Lakehouse example_lh failed: 2 lakehouses named "
            "'example_lh'. create wrote FABRIC_WORKSPACE_ID to .env, not "
            "FABRIC_LAKEHOUSE_ID. "
            "Set FABRIC_LAKEHOUSE_ID to the one to use. Then rerun create.",
            ("lakehouses", "example_lh", 2),
            {"FABRIC_WORKSPACE_ID": WS},
        ),
        id="lakehouse-duplicate",
    ),
    pytest.param(
        Unsettled(
            {**NAMES, "FABRIC_LAKEHOUSE_NAME": "Example_LH"},
            ["capacities_list", *LISTED, "lakehouses_list"],
            FabricCaseOnlyNameError,
            "Find Fabric Lakehouse Example_LH failed: no lakehouses named exactly "
            "'Example_LH'; 'example_lh' differs only in case. create wrote "
            "FABRIC_WORKSPACE_ID to .env, not FABRIC_LAKEHOUSE_ID. "
            "Set FABRIC_LAKEHOUSE_NAME to the exact name, or rename the Lakehouse. "
            "Then rerun create.",
            ("lakehouses", "Example_LH", ("example_lh",)),
            {"FABRIC_WORKSPACE_ID": WS},
        ),
        id="lakehouse-case-only",
    ),
]


@pytest.mark.parametrize("case", UNSETTLED_NAMES)
def test_a_name_create_cannot_settle_says_how_to_fix_it(
    make_ctx: ContextFactory, tmp_path: Path, case: Unsettled
) -> None:
    # Two items with the name, or only a case-only match: the fix names the
    # setting create reads to pick one, and nothing is POSTed.
    ctx, transport = over(make_ctx, case.env, *case.fixtures)
    with pytest.raises(case.error) as excinfo:
        workspace.run(ctx, "create")
    got = excinfo.value
    assert str(got) == case.message
    extra = got.count if isinstance(got, FabricDuplicateNameError) else got.case_matches
    assert (got.what, got.name, extra) == case.detail
    assert all(line.startswith("GET ") for line in sent(transport))
    assert fabric_saved(tmp_path) == case.saved
    transport.assert_all_used()


def test_an_unknown_lookup_gets_the_plain_rerun_hint() -> None:
    with (
        pytest.raises(FabricDuplicateNameError) as excinfo,
        workspace._rerun_hint(workspace.NOTHING_WRITTEN),
    ):
        raise FabricDuplicateNameError("folders", "f", 2)
    assert str(excinfo.value) == f"2 folders named 'f'. {NOTHING_WRITTEN}"
    assert (excinfo.value.what, excinfo.value.count) == ("folders", 2)


def test_create_sends_no_post_when_the_name_differs_only_in_case(
    make_ctx: ContextFactory, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # The list holds example-ws. A case-only match must not read as missing.
    env = {**NAMES, "FABRIC_WORKSPACE_NAME": "Example-WS"}
    ctx, transport = over(make_ctx, env, "capacities_list", *LISTED)
    with pytest.raises(FabricApiError) as excinfo:
        workspace.run(ctx, "create")
    assert str(excinfo.value) == CASE_ONLY
    assert not any(line.startswith("POST") for line in sent(transport))
    transport.assert_all_used()

    replay = ReplayTransport([fx(f) for f in ("capacities_list", *LISTED)])

    def make(*, dry_run: bool, assume_yes: bool) -> Context:
        auth = AzureAuth(StaticCredential(), replay)
        return make_ctx(dict(env), dry_run=dry_run, assume_yes=assume_yes, azure=auth)

    capsys.readouterr()
    assert cli.main(["fabric", "workspace", "create", "--yes"], make) == 1
    assert f"ERROR: {CASE_ONLY}" in printed(capsys)[1]
    assert not any(line.startswith("POST") for line in sent(replay))
    replay.assert_all_used()
    assert fabric_saved(tmp_path) == {}


@pytest.mark.parametrize("name", ["renamed-ws", "Example-WS"])
def test_a_configured_id_with_another_name_raises(
    make_ctx: ContextFactory, name: str
) -> None:
    env = {**IDS, "FABRIC_WORKSPACE_NAME": name}
    ctx, transport = over(make_ctx, env, "capacities_list", "workspace_get")
    with pytest.raises(InfraError) as excinfo:
        workspace.run(ctx, "create")
    assert str(excinfo.value) == (
        "Get Fabric workspace for FABRIC_WORKSPACE_ID: expected displayName "
        f"'{name}', got 'example-ws'. create wrote nothing to .env. "
        f"{CHECK_WORKSPACE} Then rerun create."
    )
    assert len(sent(transport)) == 2


@pytest.mark.parametrize(
    ("wrong", "match"),
    [
        (
            fx("lakehouse_get_wrong_name"),
            "expected displayName 'example_lh', got 'other_lh'",
        ),
        (
            changed("lakehouse_get", workspaceId=WS2),
            f"expected workspaceId '{WS}', got '{WS2}'",
        ),
    ],
    ids=["other-name", "other-workspace"],
)
@pytest.mark.parametrize(
    ("action", "before"),
    [("create", ["capacities_list", "workspace_get"]), ("show", ["workspace_get"])],
)
def test_a_configured_lakehouse_id_that_does_not_match_raises(  # noqa: PLR0913, PLR0917
    make_ctx: ContextFactory,
    tmp_path: Path,
    action: str,
    before: Sequence[str],
    wrong: Fixture,
    match: str,
) -> None:
    ctx, transport = over(make_ctx, IDS, *before, wrong)
    with pytest.raises(InfraError) as excinfo:
        workspace.run(ctx, action)
    assert all(line.startswith("GET ") for line in sent(transport))
    problem = f"Get Fabric Lakehouse for FABRIC_LAKEHOUSE_ID: {match}."
    if action == "create":
        assert str(excinfo.value) == (
            f"{problem} create wrote FABRIC_WORKSPACE_ID to .env, not "
            f"FABRIC_LAKEHOUSE_ID. {CHECK_LAKEHOUSE} Then rerun create."
        )
        assert fabric_saved(tmp_path) == {"FABRIC_WORKSPACE_ID": WS}
    else:
        assert str(excinfo.value) == f"{problem} {CHECK_LAKEHOUSE}"
        assert not (tmp_path / ".env").exists()
    transport.assert_all_used()


# show and delete


def test_show_prints_the_ids_and_writes_nothing(
    make_ctx: ContextFactory, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    ctx, transport = over(make_ctx, IDS, "workspace_get", "lakehouse_get")
    assert workspace.run(ctx, "show") == 0
    assert sent(transport) == [f"GET {WORKSPACES}/{WS}", f"GET {LAKEHOUSES}/{LH}"]
    assert printed(capsys)[0] == [f"{name}={value}" for name, value in SAVED.items()]
    assert not (tmp_path / ".env").exists()


def test_a_lakehouse_with_no_default_schema_warns(
    make_ctx: ContextFactory, capsys: pytest.CaptureFixture[str]
) -> None:
    got = fx("lakehouse_get").response.body
    assert isinstance(got, dict)
    properties = got["properties"]
    assert isinstance(properties, dict)
    no_schema = changed(
        "lakehouse_get", properties={**properties, "defaultSchema": None}
    )
    ctx, _ = over(make_ctx, IDS, "workspace_get", no_schema)
    assert workspace.run(ctx, "show") == 0
    assert "WARN: Lakehouse example_lh reports no defaultSchema" in printed(capsys)[1]


@pytest.mark.parametrize(
    ("env", "reads", "match"),
    [
        (
            {**IDS, "FABRIC_WORKSPACE_NAME": "Example-WS"},
            ["workspace_get"],
            "Get Fabric workspace for FABRIC_WORKSPACE_ID: expected displayName "
            f"'Example-WS', got 'example-ws'. {CHECK_WORKSPACE}",
        ),
        (
            {**IDS, "FABRIC_LAKEHOUSE_NAME": "Example_LH"},
            ["workspace_get", "lakehouse_get"],
            "Get Fabric Lakehouse for FABRIC_LAKEHOUSE_ID: expected displayName "
            f"'Example_LH', got 'example_lh'. {CHECK_LAKEHOUSE}",
        ),
    ],
    ids=["workspace", "lakehouse"],
)
def test_show_with_a_name_that_differs_only_in_case_raises(
    make_ctx: ContextFactory,
    capsys: pytest.CaptureFixture[str],
    env: Mapping[str, str],
    reads: Sequence[str],
    match: str,
) -> None:
    ctx, transport = over(make_ctx, env, *reads)
    with pytest.raises(InfraError) as excinfo:
        workspace.run(ctx, "show")
    assert str(excinfo.value) == match
    assert printed(capsys)[0] == []
    transport.assert_all_used()


def test_show_while_the_endpoint_provisions_prints_the_ids_and_raises(
    make_ctx: ContextFactory, capsys: pytest.CaptureFixture[str]
) -> None:
    ctx, _ = over(make_ctx, IDS, "workspace_get", "lakehouse_get_provisioning")
    with pytest.raises(InfraError) as excinfo:
        workspace.run(ctx, "show")
    assert str(excinfo.value) == PROVISIONING
    ids = [f"FABRIC_WORKSPACE_ID={WS}", f"FABRIC_LAKEHOUSE_ID={LH}"]
    assert printed(capsys)[0] == ids


def test_show_with_a_failed_endpoint_raises(
    make_ctx: ContextFactory, capsys: pytest.CaptureFixture[str]
) -> None:
    got = fx("lakehouse_get").response.body
    assert isinstance(got, dict)
    properties = got["properties"]
    assert isinstance(properties, dict)
    sql = properties["sqlEndpointProperties"]
    assert isinstance(sql, dict)
    # The connection string stays, so only the status says the endpoint failed.
    failed = {**sql, "provisioningStatus": "Failed"}
    lakehouse = changed(
        "lakehouse_get", properties={**properties, "sqlEndpointProperties": failed}
    )
    ctx, _ = over(make_ctx, IDS, "workspace_get", lakehouse)
    with pytest.raises(InfraError) as excinfo:
        workspace.run(ctx, "show")
    assert str(excinfo.value) == (
        "The SQL endpoint of Lakehouse example_lh failed to provision. Check the "
        "Lakehouse in the Fabric portal, then rerun create to write "
        "FABRIC_SQL_ENDPOINT to .env."
    )
    assert printed(capsys)[0] == [
        f"FABRIC_WORKSPACE_ID={WS}",
        f"FABRIC_LAKEHOUSE_ID={LH}",
    ]


def test_show_with_no_workspace_raises(make_ctx: ContextFactory) -> None:
    gone = error_fx("workspace_get", 404, "WorkspaceNotFound")
    ctx, _ = over(make_ctx, IDS, gone)
    with pytest.raises(InfraError, match="workspace example-ws does not exist"):
        workspace.run(ctx, "show")


@pytest.mark.parametrize(
    ("env", "reads"),
    [
        (IDS, ["workspace_get", error_fx("lakehouse_get", 404, "ItemNotFound")]),
        (NAMES, [*LISTED, fx("lakehouses_list", body=EMPTY)]),
        (
            {**NAMES, "FABRIC_WORKSPACE_ID": WS},
            ["workspace_get", fx("lakehouses_list", body=EMPTY)],
        ),
    ],
    ids=["by-id", "by-name", "workspace-id-only"],
)
def test_show_with_no_lakehouse_prints_the_workspace_id_and_raises(
    make_ctx: ContextFactory,
    capsys: pytest.CaptureFixture[str],
    env: Mapping[str, str],
    reads: Sequence[Fixture | str],
) -> None:
    ctx, transport = over(make_ctx, env, *reads)
    with pytest.raises(
        InfraError, match="Lakehouse example_lh does not exist in workspace example-ws"
    ):
        workspace.run(ctx, "show")
    assert printed(capsys)[0] == [f"FABRIC_WORKSPACE_ID={WS}"]
    transport.assert_all_used()


def test_delete_asks_then_deletes(
    make_ctx: ContextFactory, capsys: pytest.CaptureFixture[str]
) -> None:
    ctx, transport = over(make_ctx, IDS, "workspace_get", "workspace_delete")
    assert workspace.run(ctx, "delete") == 0
    assert sent(transport) == [f"GET {WORKSPACES}/{WS}", f"DELETE {WORKSPACES}/{WS}"]
    assert (
        f"Confirmed by --yes: Delete Fabric workspace example-ws ({WS}) and every "
        f"item in it, including Lakehouse example_lh ({LH})?"
    ) in printed(capsys)[1]
    transport.assert_all_used()


@pytest.mark.parametrize(
    ("env", "question"),
    [
        (
            IDS,
            f"Delete Fabric workspace example-ws ({WS}) and every item in it, "
            f"including Lakehouse example_lh ({LH})?",
        ),
        (
            {**NAMES, "FABRIC_WORKSPACE_ID": WS},
            f"Delete Fabric workspace example-ws ({WS}) and every item in it?",
        ),
    ],
    ids=["with-lakehouse-id", "workspace-id-only"],
)
def test_delete_names_the_lakehouse_only_when_its_id_is_set(
    make_ctx: ContextFactory,
    asker: Asker,
    env: Mapping[str, str],
    question: str,
) -> None:
    transport = ReplayTransport([fx("workspace_get"), fx("workspace_delete")])
    auth = AzureAuth(StaticCredential(), transport)
    ctx = make_ctx(dict(env), assume_yes=False, azure=auth)
    assert workspace.run(ctx, "delete") == 0
    assert asker.prompts == [f"{question} Type yes to continue: "]
    assert sent(transport) == [f"GET {WORKSPACES}/{WS}", f"DELETE {WORKSPACES}/{WS}"]
    transport.assert_all_used()


def test_delete_needs_the_workspace_id(make_ctx: ContextFactory) -> None:
    ctx, transport = over(make_ctx, NAMES)
    with pytest.raises(InfraConfigError) as excinfo:
        workspace.run(ctx, "delete")
    assert str(excinfo.value) == NEEDS_ID
    assert transport.received == []


def test_delete_with_yes_and_no_id_exits_2_and_sends_nothing(
    make_ctx: ContextFactory, capsys: pytest.CaptureFixture[str]
) -> None:
    transport = ReplayTransport([])

    def make(*, dry_run: bool, assume_yes: bool) -> Context:
        assert assume_yes
        auth = AzureAuth(StaticCredential(), transport)
        return make_ctx(dict(NAMES), dry_run=dry_run, assume_yes=assume_yes, azure=auth)

    assert cli.main(["fabric", "workspace", "delete", "--yes"], make) == 2
    assert f"ERROR: {NEEDS_ID}" in printed(capsys)[1]
    assert transport.received == []


@pytest.mark.parametrize(
    ("env", "fixtures", "error", "match"),
    [
        (
            {**IDS, "FABRIC_WORKSPACE_NAME": "renamed-ws"},
            ["workspace_get"],
            InfraError,
            "expected displayName 'renamed-ws', got 'example-ws'",
        ),
        (
            {**IDS, "FABRIC_WORKSPACE_NAME": "Example-WS"},
            ["workspace_get"],
            InfraError,
            "expected displayName 'Example-WS', got 'example-ws'",
        ),
        (
            {**NAMES, "FABRIC_WORKSPACE_NAME": "dup-ws"},
            [],
            InfraConfigError,
            "workspace delete needs FABRIC_WORKSPACE_ID",
        ),
        ({**IDS, "FABRIC_WORKSPACE_NAME": ""}, [], InfraConfigError, "WORKSPACE_NAME"),
    ],
    ids=["renamed", "name-case", "no-id", "no-name"],
)
def test_delete_refuses_without_a_delete(
    make_ctx: ContextFactory,
    env: Mapping[str, str],
    fixtures: Sequence[str],
    error: type[InfraError],
    match: str,
) -> None:
    ctx, transport = over(make_ctx, env, *fixtures)
    with pytest.raises(error, match=match):
        workspace.run(ctx, "delete")
    assert not any(line.startswith("DELETE") for line in sent(transport))
    transport.assert_all_used()


RENAMED = {**IDS, "FABRIC_WORKSPACE_NAME": "renamed-ws"}
KEPT = (
    "Get Fabric workspace for FABRIC_WORKSPACE_ID: expected displayName "
    f"'renamed-ws', got 'example-ws'. {CHECK_WORKSPACE}"
)


def test_delete_of_a_renamed_workspace_keeps_it_and_asks_nothing(
    make_ctx: ContextFactory, asker: Asker
) -> None:
    # Teardown tells a kept workspace by its type, never by its message.
    transport = ReplayTransport([fx("workspace_get")])
    auth = AzureAuth(StaticCredential(), transport)
    ctx = make_ctx(dict(RENAMED), assume_yes=False, azure=auth)
    with pytest.raises(workspace.WorkspaceKeptError) as excinfo:
        workspace.run(ctx, "delete")
    assert isinstance(excinfo.value, InfraError)
    assert str(excinfo.value) == KEPT
    assert asker.prompts == []
    assert sent(transport) == [f"GET {WORKSPACES}/{WS}"]
    transport.assert_all_used()


def test_create_on_a_renamed_workspace_still_needs_a_fix(
    make_ctx: ContextFactory,
) -> None:
    # Only delete keeps a workspace. Create and show raise the fix error.
    ctx, transport = over(make_ctx, RENAMED, "capacities_list", "workspace_get")
    with pytest.raises(workspace.NeedsFixError) as excinfo:
        workspace.run(ctx, "create")
    assert not isinstance(excinfo.value, workspace.WorkspaceKeptError)
    assert excinfo.value.fix == f"{CHECK_WORKSPACE} Then rerun create."
    assert not any(line.startswith("POST") for line in sent(transport))
    transport.assert_all_used()


def test_a_create_stopped_by_the_user_says_it_wrote_nothing(
    make_ctx: ContextFactory, tmp_path: Path
) -> None:
    transport = ReplayTransport(
        [fx("capacities_list"), fx("workspaces_list", body=EMPTY)]
    )
    auth = AzureAuth(StaticCredential(), transport)
    ctx = make_ctx(dict(NAMES), assume_yes=False, azure=auth)
    ctx.ask = lambda _: "no"
    with pytest.raises(InfraError) as excinfo:
        workspace.run(ctx, "create")
    # A plain infra error keeps its type and gets "Rerun create.".
    assert type(excinfo.value) is InfraError
    assert str(excinfo.value) == (
        "Stopped by user. create wrote nothing to .env. Rerun create."
    )
    assert not any(line.startswith("POST") for line in sent(transport))
    assert not (tmp_path / ".env").exists()
    transport.assert_all_used()


def test_delete_stops_when_the_answer_is_no(make_ctx: ContextFactory) -> None:
    transport = ReplayTransport([fx("workspace_get")])
    auth = AzureAuth(StaticCredential(), transport)
    ctx = make_ctx(IDS, assume_yes=False, azure=auth)
    ctx.ask = lambda _: "no"
    with pytest.raises(InfraError, match="Stopped by user"):
        workspace.run(ctx, "delete")
    assert sent(transport) == [f"GET {WORKSPACES}/{WS}"]


def test_delete_of_a_missing_workspace_does_nothing(
    make_ctx: ContextFactory, capsys: pytest.CaptureFixture[str]
) -> None:
    gone = error_fx("workspace_get", 404, "WorkspaceNotFound")
    ctx, transport = over(make_ctx, IDS, gone)
    assert workspace.run(ctx, "delete") == 0
    assert sent(transport) == [f"GET {WORKSPACES}/{WS}"]
    assert (
        f"Workspace example-ws ({WS}) does not exist. Nothing to delete."
        in printed(capsys)[1]
    )


# verify_workspace_id(s)


def test_verify_passes_when_everything_matches(make_ctx: ContextFactory) -> None:
    ctx, transport = over(make_ctx, IDS, "workspace_get", "lakehouse_get")
    workspace.verify_workspace_ids(ctx)
    assert sent(transport) == [f"GET {WORKSPACES}/{WS}", f"GET {LAKEHOUSES}/{LH}"]


# A workspace id with letters, so its case can differ.
LETTERED = "aaaaaaaa-1111-4111-8111-bbbbbbbbbbbb"


@pytest.mark.parametrize(
    ("workspace_id", "name", "mismatch"),
    [
        pytest.param(LETTERED, "example-ws", None, id="match"),
        pytest.param(LETTERED.upper(), "example-ws", None, id="id-case"),
        pytest.param(
            LETTERED,
            "Example-WS",
            ("displayName", "Example-WS", "example-ws"),
            id="name-case",
        ),
        pytest.param(WS2, "renamed-ws", ("id", WS2, LETTERED), id="id-first"),
    ],
)
def test_workspace_mismatch_needs_the_id_in_any_case_and_the_exact_name(
    workspace_id: str, name: str, mismatch: tuple[str, str, str] | None
) -> None:
    got = changed("workspace_get", id=LETTERED).response.body
    found = Workspace.model_validate(got)
    assert (found.id, found.display_name) == (LETTERED, "example-ws")
    assert workspace.workspace_mismatch(found, workspace_id, name) == mismatch


def test_verify_matches_ids_in_any_case(make_ctx: ContextFactory) -> None:
    # Fabric answers with lower-case ids. The settings hold upper-case ones.
    ws, lh = (
        "aaaaaaaa-1111-4111-8111-bbbbbbbbbbbb",
        "cccccccc-3333-4333-8333-dddddddddddd",
    )
    env = {
        **NAMES,
        "FABRIC_WORKSPACE_ID": ws.upper(),
        "FABRIC_LAKEHOUSE_ID": lh.upper(),
    }
    ws_url = f"{WORKSPACES}/{ws.upper()}"
    lh_url = f"{ws_url}/lakehouses/{lh.upper()}"
    ctx, transport = over(
        make_ctx,
        env,
        at(changed("workspace_get", id=ws), ws_url),
        at(changed("lakehouse_get", id=lh, workspaceId=ws), lh_url),
    )
    workspace.verify_workspace_ids(ctx)
    assert sent(transport) == [f"GET {ws_url}", f"GET {lh_url}"]
    transport.assert_all_used()


@pytest.mark.parametrize(
    ("env", "fixtures", "match"),
    [
        (IDS, [changed("workspace_get", id=LH)], f"expected id '{WS}', got '{LH}'"),
        (
            {**IDS, "FABRIC_WORKSPACE_NAME": "other-ws"},
            ["workspace_get"],
            "expected displayName 'other-ws', got 'example-ws'",
        ),
        (
            {**IDS, "FABRIC_WORKSPACE_NAME": "Example-WS"},
            ["workspace_get"],
            "expected displayName 'Example-WS', got 'example-ws'",
        ),
        (
            {**IDS, "FABRIC_WORKSPACE_NAME": ""},
            ["workspace_get"],
            "expected displayName '', got 'example-ws'",
        ),
        (
            IDS,
            ["workspace_get", "lakehouse_get_wrong_name"],
            "expected displayName 'example_lh', got 'other_lh'",
        ),
        (
            {**IDS, "FABRIC_LAKEHOUSE_NAME": "Example_LH"},
            ["workspace_get", "lakehouse_get"],
            "expected displayName 'Example_LH', got 'example_lh'",
        ),
        (
            IDS,
            ["workspace_get", changed("lakehouse_get", id=WS)],
            f"expected id '{LH}', got '{WS}'",
        ),
        (
            IDS,
            ["workspace_get", changed("lakehouse_get", workspaceId=LH)],
            f"expected workspaceId '{WS}', got '{LH}'",
        ),
    ],
    ids=[
        "ws-id",
        "ws-name",
        "ws-name-case",
        "ws-name-empty",
        "lh-name",
        "lh-name-case",
        "lh-id",
        "lh-workspace",
    ],
)
def test_verify_raises_on_a_difference(
    make_ctx: ContextFactory,
    env: Mapping[str, str],
    fixtures: Sequence[Fixture | str],
    match: str,
) -> None:
    ctx, _ = over(make_ctx, env, *fixtures)
    with pytest.raises(InfraError) as excinfo:
        workspace.verify_workspace_ids(ctx)
    # verify gives no fix steps, so the message ends at the difference.
    assert type(excinfo.value) is InfraError
    assert str(excinfo.value).endswith(f": {match}")


def test_verify_workspace_id_reads_only_the_workspace(
    make_ctx: ContextFactory,
) -> None:
    ctx, transport = over(make_ctx, IDS, "workspace_get")
    workspace.verify_workspace_id(ctx)
    assert sent(transport) == [f"GET {WORKSPACES}/{WS}"]


def test_verify_raises_on_a_404(make_ctx: ContextFactory) -> None:
    ctx, _ = over(make_ctx, IDS, error_fx("workspace_get", 404, "WorkspaceNotFound"))
    with pytest.raises(
        FabricNotFoundError, match=r"FABRIC_WORKSPACE_ID failed.*404"
    ) as excinfo:
        workspace.verify_workspace_id(ctx)
    assert excinfo.value.status == 404
    assert excinfo.value.error_code == "WorkspaceNotFound"


class ThrottledError(FabricApiError):
    """A Fabric error whose constructor takes other arguments than the base."""

    def __init__(self, retry_after: float) -> None:
        super().__init__("throttled", status=429, error_code="TooManyRequests")
        self.retry_after = retry_after


def _in_step() -> None:
    def call() -> None:
        raise ThrottledError(retry_after=7.5)

    workspace._step("Get Fabric thing", call)


def _in_rerun_hint() -> None:
    with workspace._rerun_hint(workspace.NOTHING_WRITTEN):
        raise ThrottledError(retry_after=7.5)


@pytest.mark.parametrize(
    ("raise_it", "message"),
    [
        pytest.param(_in_step, "Get Fabric thing failed: throttled", id="step"),
        pytest.param(_in_rerun_hint, f"throttled. {NOTHING_WRITTEN}", id="rerun-hint"),
    ],
)
def test_a_reworded_error_keeps_its_type_and_attributes(
    raise_it: Callable[[], None], message: str
) -> None:
    # The new message only: the type, status, code and every attribute stay.
    with pytest.raises(ThrottledError) as excinfo:
        raise_it()
    error = excinfo.value
    assert str(error) == message
    assert (error.status, error.error_code, error.retry_after) == (
        429,
        "TooManyRequests",
        7.5,
    )
    assert isinstance(error.__cause__, ThrottledError)
    assert str(error.__cause__) == "throttled"


# failed reads

# Each case: the action, the settings, the responses before the failing read,
# and the fixture of the read that fails.
READS = [
    ("create", NAMES, [], "capacities_list"),
    ("create", NAMES, ["capacities_list"], "workspaces_list"),
    ("create", IDS, ["capacities_list"], "workspace_get"),
    ("create", NAMES, ["capacities_list", *LISTED], "lakehouses_list"),
    ("create", IDS, ["capacities_list", "workspace_get"], "lakehouse_get"),
    ("show", IDS, [], "workspace_get"),
    ("show", IDS, ["workspace_get"], "lakehouse_get"),
    ("delete", IDS, [], "workspace_get"),
    ("verify", IDS, [], "workspace_get"),
    ("verify", IDS, ["workspace_get"], "lakehouse_get"),
]


def act(ctx: Context, action: str) -> None:
    if action == "verify":
        workspace.verify_workspace_ids(ctx)
    else:
        workspace.run(ctx, action)


@pytest.mark.parametrize(("action", "env", "before", "failing"), READS)
@READ_ERRORS
@pytest.mark.usefixtures("no_retry")
def test_a_failed_read_raises_and_names_the_step(  # noqa: PLR0913, PLR0917
    make_ctx: ContextFactory,
    tmp_path: Path,
    action: str,
    env: Mapping[str, str],
    before: Sequence[str],
    failing: str,
    status: int,
    code: str,
) -> None:
    ctx, transport = over(make_ctx, env, *before, error_fx(failing, status, code))
    with pytest.raises(
        FabricApiError, match=f"Fabric .* failed: .* {status}: {code}"
    ) as excinfo:
        act(ctx, action)
    assert not any(line.startswith(("POST", "DELETE")) for line in sent(transport))
    assert (excinfo.value.status, excinfo.value.error_code) == (status, code)
    # In create, the workspace id is saved before any Lakehouse call.
    wrote = action == "create" and failing.startswith("lakehouse")
    assert fabric_saved(tmp_path) == ({"FABRIC_WORKSPACE_ID": WS} if wrote else {})
    if action == "create":
        hint = WORKSPACE_WRITTEN if wrote else NOTHING_WRITTEN
        assert str(excinfo.value).endswith(f"{status}: {code}: no. {hint}")
    transport.assert_all_used()


# dry runs and fab


def test_create_dry_run_sends_nothing_and_logs_each_label(
    make_ctx: ContextFactory, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    # The default make_ctx transport fails on any request.
    assert workspace.run(make_ctx(NAMES, dry_run=True), "create") == 0
    out, err = printed(capsys)
    assert labels(err) == [
        "GET /v1/capacities # find F4 Capacity",
        "GET /v1/workspaces # find example-ws",
        "POST /v1/workspaces",
        "GET /v1/workspaces/<workspace-id>/lakehouses # find example_lh",
        "POST /v1/workspaces/<workspace-id>/lakehouses",
    ]
    env_file = tmp_path / ".env"
    steps = [s for s in err.splitlines() if s.startswith(("+ ", "[dry-run] Would w"))]
    assert steps[2:] == [
        "+ POST /v1/workspaces",
        "[dry-run] Would write FABRIC_LAKEHOUSE_ID, FABRIC_SQL_ENDPOINT, "
        f"FABRIC_WORKSPACE_ID to {env_file} (mode 600)",
        "+ GET /v1/workspaces/<workspace-id>/lakehouses # find example_lh",
        "+ POST /v1/workspaces/<workspace-id>/lakehouses",
        f"[dry-run] Would write FABRIC_LAKEHOUSE_ID to {env_file} (mode 600)",
        f"[dry-run] Would write FABRIC_SQL_ENDPOINT to {env_file} (mode 600)",
    ]
    assert out == [
        "FABRIC_WORKSPACE_ID=<workspace-id>",
        "FABRIC_LAKEHOUSE_ID=<lakehouse-id>",
        "FABRIC_SQL_ENDPOINT=<sql-endpoint>",
    ]
    assert not (tmp_path / ".env").exists()


def test_delete_dry_run_sends_nothing_and_logs_each_label(
    make_ctx: ContextFactory, capsys: pytest.CaptureFixture[str]
) -> None:
    assert workspace.run(make_ctx(IDS, dry_run=True), "delete") == 0
    assert labels(printed(capsys)[1]) == [
        f"GET /v1/workspaces/{WS}",
        f"DELETE /v1/workspaces/{WS}",
    ]


def test_verify_dry_run_sends_nothing(
    make_ctx: ContextFactory, capsys: pytest.CaptureFixture[str]
) -> None:
    workspace.verify_workspace_ids(make_ctx(IDS, dry_run=True))
    assert labels(printed(capsys)[1]) == [
        f"GET /v1/workspaces/{WS}",
        f"GET /v1/workspaces/{WS}/lakehouses/{LH}",
    ]


def refuse_fab(
    args: Sequence[str], env: Mapping[str, str], *, capture: bool
) -> Completed:
    """A ``Context.shell`` that fails on any ``fab`` command."""
    if args and args[0] == "fab":
        raise AssertionError(f"ran {list(args)}")
    return Completed(0)


@pytest.mark.parametrize(
    ("action", "fixtures"),
    [
        ("create", ["capacities_list", "workspace_get", "lakehouse_get"]),
        ("show", ["workspace_get", "lakehouse_get"]),
        ("delete", ["workspace_get", "workspace_delete"]),
    ],
)
def test_no_action_runs_fab(
    make_ctx: ContextFactory, tmp_path: Path, action: str, fixtures: Sequence[str]
) -> None:
    # No fab on PATH either, so a require_cmd("fab") would raise.
    empty = tmp_path / "empty-bin"
    empty.mkdir()
    ctx, transport = over(make_ctx, {**IDS, "PATH": str(empty)}, *fixtures)
    ctx.shell = refuse_fab
    assert workspace.run(ctx, action) == 0
    transport.assert_all_used()


def test_workspace_runs_no_fab() -> None:
    """A tripwire next to the behavior tests."""
    source = inspect.getsource(workspace)
    assert '"fab"' not in source
    for name in ("fab_exists", "workspace_path", "lakehouse_path"):
        assert not hasattr(workspace, name), name
    assert "require_cmd" not in source
    assert "fab auth login" not in source


# find_workspace_id is the by-name lookup that principals and federation share.
FIND = "GET /v1/workspaces # find example-ws"


def test_find_workspace_id_finds_by_name_even_with_an_id_set(
    make_ctx: ContextFactory, capsys: pytest.CaptureFixture[str]
) -> None:
    ctx, transport = over(make_ctx, IDS, *LISTED)
    assert workspace.find_workspace_id(ctx) == WS
    assert labels(printed(capsys)[1]) == [FIND]
    assert all(r.startswith(f"GET {WORKSPACES}") for r in sent(transport))
    assert f"GET {WORKSPACES}/{WS}" not in sent(transport)
    transport.assert_all_used()


def test_find_workspace_id_is_none_for_a_missing_name(
    make_ctx: ContextFactory,
) -> None:
    ctx, transport = over(make_ctx, NAMES, fx("workspaces_list", body=EMPTY))
    assert workspace.find_workspace_id(ctx) is None
    transport.assert_all_used()


@pytest.mark.parametrize(
    ("given", "expected"),
    [((), "<workspace-id>"), (("<fabric-workspace-id>",), "<fabric-workspace-id>")],
    ids=["default", "caller's"],
)
def test_a_dry_run_find_returns_the_placeholder_and_sends_nothing(
    make_ctx: ContextFactory,
    capsys: pytest.CaptureFixture[str],
    given: tuple[str, ...],
    expected: str,
) -> None:
    transport = ReplayTransport([])
    auth = AzureAuth(StaticCredential(), transport)
    ctx = make_ctx(dict(NAMES), dry_run=True, azure=auth)
    assert workspace.find_workspace_id(ctx, *given) == expected
    assert labels(printed(capsys)[1]) == [FIND]
    assert transport.received == []


@READ_ERRORS
@pytest.mark.usefixtures("no_retry")
def test_a_failed_find_raises(make_ctx: ContextFactory, status: int, code: str) -> None:
    ctx, transport = over(make_ctx, NAMES, error_fx("workspaces_list", status, code))
    with pytest.raises(FabricApiError) as excinfo:
        workspace.find_workspace_id(ctx)
    assert (excinfo.value.status, excinfo.value.error_code) == (status, code)
    transport.assert_all_used()
