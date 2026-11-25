"""``pharma-infra teardown smoke|all`` with replayed Azure calls and fake SDK clients.

Rules:

- ``teardown smoke`` needs FABRIC_WORKSPACE_NAME as well as the ids. Before it
  asks or removes anything, it checks the names against the ids with
  ``verify_target``: GET the workspace, then GET the Lakehouse. A different
  displayName, a Lakehouse in another workspace or a failed GET raises, and
  nothing is deleted.
- ``teardown smoke`` needs no ``fab`` CLI. For Files/smoke, then
  Tables/dbo/<t>, then Tables/<t>, it checks the path with ``OneLake.exists``
  and deletes it with ``OneLake.delete_directory``. A deleted table is
  followed by one SQL endpoint metadata refresh. A dry run prints a label for
  each call and sends no request.
- ``_capacity_paused`` reads the capacity through ``capacity.state``: Paused
  is True, Active and 404 are False, a 403 or 500 raises ``InfraError`` so
  ``teardown all`` stops before it deletes anything, and a dry run reads
  nothing.
- ``teardown all`` goes on after a wrapped SDK error in a step.
- ``teardown all`` checks the Fabric target with ``verify_target`` after any
  capacity resume and before the first delete. A mismatch stops the whole
  teardown, suspends a capacity it resumed, and deletes nothing. A failed read
  (a ``FabricApiError`` such as a 404) is a per-step failure and the rest run.
  No FABRIC_WORKSPACE_ID skips the check with one line. FABRIC_WORKSPACE_ID
  without FABRIC_WORKSPACE_NAME stops like a mismatch, before any GET. A dry
  run sends nothing and prints a "Would verify target" line before the deletes.
"""

from __future__ import annotations

import re
import tempfile
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from urllib.parse import urlsplit

import pytest
from azure.core.pipeline.transport import HttpTransport
from databricks.sdk.errors import NotFound
from databricks.sdk.service.dashboards import GenieListSpacesResponse, GenieSpace

from pharma_infra import cli, teardown
from pharma_infra.core.context import Context, InfraConfigError, InfraError
from pharma_infra.fabric import smoke
from pharma_infra.fabric.workspace import DEFAULT_LAKEHOUSE
from pharma_load.azure_auth import AzureAuth
from pharma_load.fabric_api import FabricApiError, FabricNotFoundError
from pharma_load.report import LoadError

from ..azure_replay import (
    Fixture,
    NoSleepReplay,
    StaticCredential,
    load_fixture,
)
from ..pharma_load.test_fabric_loader import _ids_in_upper_case
from .conftest import ContextFactory
from .test_fabric_smoke import BASE as FABRIC
from .test_fabric_smoke import BLOB, DFS, LH, WS, dfs, fabric, sent

ENV = {
    "FABRIC_WORKSPACE_NAME": "example-ws",
    "FABRIC_LAKEHOUSE_NAME": "example_lh",
    "FABRIC_WORKSPACE_ID": WS,
    "FABRIC_LAKEHOUSE_ID": LH,
    "FABRIC_SMOKE_TABLE": "table_a",
    "GENIE_PARENT_PATH": "/Shared/smoke",
}
SQL_ENDPOINT = "44444444-4444-4444-8444-444444444444"
OPERATION = "55555555-5555-4555-8555-555555555555"
# teardown.smoke as imported, before the steps fixture replaces it.
REAL_SMOKE = teardown.smoke
WORK_DIR = str(Path(tempfile.gettempdir()) / "semantic-pharma-smoke")


@dataclass
class FakeGenie:
    spaces: list[GenieSpace] = field(default_factory=list)
    trashed: list[str] = field(default_factory=list)

    def list_spaces(self) -> GenieListSpacesResponse:
        return GenieListSpacesResponse(spaces=self.spaces)

    def trash_space(self, space_id: str) -> None:
        self.trashed.append(space_id)


@dataclass
class FakeSchemas:
    exists: bool = True
    deleted: list[tuple[str, bool]] = field(default_factory=list)

    def get(self, full_name: str) -> Any:
        if not self.exists:
            raise NotFound(f"Schema '{full_name}' does not exist.")
        return SimpleNamespace(full_name=full_name)

    def delete(self, full_name: str, *, force: bool) -> None:
        self.deleted.append((full_name, force))


def _workspace(schema_exists: bool = True) -> Any:
    spaces = [
        GenieSpace(
            space_id="a",
            title="semantic-pharma P1 smoke",
            parent_path="/Workspace/Shared/smoke/",
        ),
        GenieSpace(space_id="b", title="another space"),
        GenieSpace(
            space_id="c",
            title="semantic-pharma P1 smoke",
            parent_path="/Shared/main",
        ),
        GenieSpace(space_id="unknown", title="semantic-pharma P1 smoke"),
    ]
    return SimpleNamespace(
        genie=FakeGenie(spaces=spaces), schemas=FakeSchemas(exists=schema_exists)
    )


DBO_TABLE = "Tables/dbo/table_a"
FLAT_TABLE = "Tables/table_a"
REFRESH = ("lakehouse_get", "refresh_202", "operation_succeeded", "refresh_result")


# The workspace and Lakehouse GETs of verify_target, which match ENV.
VERIFY_NAMES = ("workspace_get", "lakehouse_get")
VERIFY = tuple(fabric(name) for name in VERIFY_NAMES)
VERIFY_SENT = [
    ("GET", f"/v1/workspaces/{WS}"),
    ("GET", f"/v1/workspaces/{WS}/lakehouses/{LH}"),
]


def delete(path: str) -> Fixture:
    return dfs("delete", path)


def assert_removed_nothing(transport: NoSleepReplay) -> None:
    """No HEAD existence check, no DELETE and no refreshMetadata POST was sent."""
    methods = {request.method for request in transport.received}
    assert "HEAD" not in methods
    assert "DELETE" not in methods
    assert not any(
        request.method == "POST"
        and urlsplit(request.url).path.endswith("/refreshMetadata")
        for request in transport.received
    )


def with_body(name: str, **fields: object) -> Fixture:
    """The Fabric fixture ``name`` with some response body fields replaced."""
    data = fabric(name).model_dump(mode="json")
    data["response"]["body"].update(fields)
    return Fixture.model_validate(data)


def failing(name: str, status: int) -> Fixture:
    """The Fabric fixture ``name`` answered with an error ``status``."""
    data = fabric(name).model_dump(mode="json")
    data["response"]["status"] = status
    data["response"]["body"] = {"errorCode": "Denied", "message": "no"}
    return Fixture.model_validate(data)


def over(
    make_ctx: ContextFactory, fixtures: Sequence[Fixture], **kwargs: Any
) -> tuple[NoSleepReplay, Context]:
    transport = NoSleepReplay(fixtures)
    auth = AzureAuth(StaticCredential(), transport)
    return transport, make_ctx(kwargs.pop("env", ENV), azure=auth, **kwargs)


def test_teardown_smoke_removes_every_object(make_ctx, shell, capsys) -> None:  # type: ignore[no-untyped-def]
    transport, ctx = over(
        make_ctx,
        [
            *VERIFY,
            dfs("head_found", "Files/smoke"),
            delete("Files/smoke"),
            dfs("head_found", DBO_TABLE),
            delete(DBO_TABLE),
            dfs("head_404", FLAT_TABLE),
            *[fabric(name) for name in REFRESH],
        ],
        workspace=(ws := _workspace()),
    )
    assert teardown.smoke(ctx, keep_fabric_table=False) == 0
    path = f"/{WS}/{LH}"
    assert sent(transport) == [
        *VERIFY_SENT,
        ("HEAD", f"{path}/Files/smoke"),
        ("DELETE", f"{path}/Files/smoke"),
        ("HEAD", f"{path}/{DBO_TABLE}"),
        ("DELETE", f"{path}/{DBO_TABLE}"),
        ("HEAD", f"{path}/{FLAT_TABLE}"),
        ("GET", f"/v1/workspaces/{WS}/lakehouses/{LH}"),
        ("POST", f"/v1/workspaces/{WS}/sqlEndpoints/{SQL_ENDPOINT}/refreshMetadata"),
        ("GET", f"/v1/operations/{OPERATION}"),
        ("GET", f"/v1/operations/{OPERATION}/result"),
    ]
    transport.assert_all_used()
    assert ws.genie.trashed == ["a"]
    assert ws.schemas.deleted == [("pharma_demo.p1_smoke", True)]
    assert shell.calls == [["rm", "-rf", WORK_DIR]]
    err = capsys.readouterr().err
    assert (
        "Remove the smoke files in Lakehouse example_lh of workspace example-ws, "
        "the smoke Genie space in /Shared/smoke"
    ) in err
    assert "Smoke cleanup finished. Logs kept in" in err


def test_teardown_smoke_keeps_the_fabric_table(make_ctx, capsys) -> None:  # type: ignore[no-untyped-def]
    transport, ctx = over(
        make_ctx,
        [*VERIFY, dfs("head_found", "Files/smoke"), delete("Files/smoke")],
        workspace=_workspace(),
    )
    assert teardown.smoke(ctx, keep_fabric_table=True) == 0
    transport.assert_all_used()
    assert not any("Tables" in request.url for request in transport.received)
    assert "The Fabric table is kept." in capsys.readouterr().err


def test_teardown_smoke_skips_what_is_gone(make_ctx, shell) -> None:  # type: ignore[no-untyped-def]
    ws = _workspace(schema_exists=False)
    ws.genie.spaces = []
    paths = ("Files/smoke", DBO_TABLE, FLAT_TABLE)
    transport, ctx = over(
        make_ctx, [*VERIFY, *(dfs("head_404", path) for path in paths)], workspace=ws
    )
    assert teardown.smoke(ctx, keep_fabric_table=False) == 0
    methods = [request.method for request in transport.received]
    assert methods == ["GET"] * 2 + ["HEAD"] * 3
    transport.assert_all_used()
    assert ws.genie.trashed == []
    assert ws.schemas.deleted == []
    assert shell.ran("rm", "-rf", WORK_DIR)


def test_teardown_smoke_stops_when_refused(make_ctx, shell, asker) -> None:  # type: ignore[no-untyped-def]
    asker.answer = "no"
    ws = _workspace()
    transport, ctx = over(make_ctx, VERIFY, workspace=ws, assume_yes=False)
    with pytest.raises(InfraError, match="Stopped by user"):
        teardown.smoke(ctx, keep_fabric_table=False)
    assert "--keep-fabric-table" in asker.prompts[0]
    assert sent(transport) == VERIFY_SENT
    assert shell.calls == []
    assert ws.genie.trashed == []


def test_teardown_smoke_does_not_trash_without_a_parent(make_ctx, capsys) -> None:  # type: ignore[no-untyped-def]
    ws = _workspace()
    env = {**ENV, "GENIE_PARENT_PATH": ""}
    _, ctx = over(
        make_ctx, [*VERIFY, dfs("head_404", "Files/smoke")], env=env, workspace=ws
    )
    assert teardown.smoke(ctx, keep_fabric_table=True) == 0
    assert ws.genie.trashed == []
    assert "set GENIE_PARENT_PATH" in capsys.readouterr().err


def test_teardown_smoke_leaves_duplicate_scoped_spaces(make_ctx, capsys) -> None:  # type: ignore[no-untyped-def]
    ws = _workspace()
    ws.genie.spaces.append(
        GenieSpace(
            space_id="duplicate",
            title="semantic-pharma P1 smoke",
            parent_path="/Shared/smoke",
        )
    )
    _, ctx = over(make_ctx, [*VERIFY, dfs("head_404", "Files/smoke")], workspace=ws)
    assert teardown.smoke(ctx, keep_fabric_table=True) == 0
    assert ws.genie.trashed == []
    assert "multiple matching Genie spaces" in capsys.readouterr().err


def test_teardown_smoke_dry_run_calls_nothing(make_ctx, shell, capsys) -> None:  # type: ignore[no-untyped-def]
    transport, ctx = over(make_ctx, [], dry_run=True)
    assert teardown.smoke(ctx, keep_fabric_table=False) == 0
    assert shell.calls == []
    assert transport.received == []
    err = capsys.readouterr().err
    verify = (
        f"+ GET {FABRIC}/workspaces/{WS}, then GET {FABRIC}/workspaces/{WS}/"
        f"lakehouses/{LH} # target check"
    )
    first_delete = f"+ DELETE {DFS}/{LH}/Files/smoke?recursive=true"
    assert verify in err
    assert first_delete in err
    ask = (
        "[dry-run] Would ask: Remove the smoke files in Lakehouse example_lh "
        "of workspace example-ws"
    )
    assert ask in err
    assert err.index(verify) < err.index(ask)
    assert err.index(verify) < err.index(first_delete)
    for line in (
        f"+ HEAD {BLOB}/{LH}/Files/smoke # existence check",
        f"+ DELETE {DFS}/{LH}/Files/smoke?recursive=true",
        f"+ HEAD {BLOB}/{LH}/{DBO_TABLE} # existence check",
        f"+ DELETE {DFS}/{LH}/{DBO_TABLE}?recursive=true",
        f"+ DELETE {DFS}/{LH}/{FLAT_TABLE}?recursive=true",
        f"+ GET {FABRIC}/workspaces/{WS}/lakehouses/{LH}, then POST {FABRIC}/"
        f"workspaces/{WS}/sqlEndpoints/<sql-endpoint-id>/refreshMetadata",
        "+ genie trash-space <space-id>",
        "+ schemas delete pharma_demo.p1_smoke --force",
        f"+ rm -rf {WORK_DIR}",
    ):
        assert line in err


def test_teardown_smoke_needs_the_lakehouse_ids(make_ctx) -> None:  # type: ignore[no-untyped-def]
    with pytest.raises(InfraError, match="FABRIC_WORKSPACE_ID"):
        teardown.smoke(make_ctx(), keep_fabric_table=False)
    env = {"FABRIC_WORKSPACE_ID": WS}
    with pytest.raises(InfraError, match="FABRIC_LAKEHOUSE_ID"):
        teardown.smoke(make_ctx(env), keep_fabric_table=False)


@pytest.mark.parametrize("lakehouse", [DEFAULT_LAKEHOUSE, ""])
def test_teardown_smoke_needs_the_workspace_name(  # type: ignore[no-untyped-def]
    make_ctx, shell, lakehouse
) -> None:
    # Without it verify_target would return early for the default Lakehouse
    # name and check nothing. An empty FABRIC_LAKEHOUSE_NAME is the default.
    env = {
        "FABRIC_WORKSPACE_NAME": "",
        "FABRIC_LAKEHOUSE_NAME": lakehouse,
        "FABRIC_WORKSPACE_ID": WS,
        "FABRIC_LAKEHOUSE_ID": LH,
    }
    transport, ctx = over(make_ctx, [], env=env, workspace=(ws := _workspace()))
    with pytest.raises(InfraConfigError, match="FABRIC_WORKSPACE_NAME"):
        teardown.smoke(ctx, keep_fabric_table=False)
    assert transport.received == []
    assert ws.genie.trashed == []
    assert ws.schemas.deleted == []
    assert shell.calls == []


def test_an_empty_lakehouse_name_is_the_default_and_still_checked(make_ctx) -> None:  # type: ignore[no-untyped-def]
    env = {**ENV, "FABRIC_LAKEHOUSE_NAME": ""}
    transport, ctx = over(make_ctx, VERIFY, env=env, workspace=_workspace())
    with pytest.raises(
        LoadError, match=f"expected displayName '{DEFAULT_LAKEHOUSE}', got 'example_lh'"
    ):
        teardown.smoke(ctx, keep_fabric_table=False)
    assert ctx.get("FABRIC_LAKEHOUSE_NAME") == DEFAULT_LAKEHOUSE
    assert sent(transport) == VERIFY_SENT


# Ids with hex letters, so an upper-case id in a body differs from the setting.
HEX_WS = "aaaaaaaa-1111-4111-8111-111111111111"
HEX_LH = "bbbbbbbb-3333-4333-8333-333333333333"


def _at_hex_ids(fixture: Fixture) -> Fixture:
    text = fixture.model_dump_json().replace(WS, HEX_WS).replace(LH, HEX_LH)
    return Fixture.model_validate_json(text)


def test_teardown_smoke_matches_ids_in_any_case(make_ctx) -> None:  # type: ignore[no-untyped-def]
    # Fabric may answer with the ids in upper case. The check still passes.
    upper = [_ids_in_upper_case(name, HEX_WS, HEX_LH) for name in VERIFY_NAMES]
    files = [dfs("head_found", "Files/smoke"), delete("Files/smoke")]
    env = {**ENV, "FABRIC_WORKSPACE_ID": HEX_WS, "FABRIC_LAKEHOUSE_ID": HEX_LH}
    transport, ctx = over(
        make_ctx, [*upper, *map(_at_hex_ids, files)], env=env, workspace=_workspace()
    )
    assert teardown.smoke(ctx, keep_fabric_table=True) == 0
    transport.assert_all_used()
    assert sent(transport)[-1] == ("DELETE", f"/{HEX_WS}/{HEX_LH}/Files/smoke")


# The workspaceId in fabric/lakehouse_get_other_workspace.json.
OTHER_WS = "11111111-1111-4111-8111-999999999999"


@pytest.mark.parametrize(
    ("fixtures", "error"),
    [
        pytest.param(
            [with_body("workspace_get", displayName="other-ws")],
            "expected displayName 'example-ws', got 'other-ws'",
            id="workspace-name",
        ),
        pytest.param(
            [VERIFY[0], with_body("lakehouse_get", displayName="other_lh")],
            "expected displayName 'example_lh', got 'other_lh'",
            id="lakehouse-name",
        ),
        pytest.param(
            [VERIFY[0], fabric("lakehouse_get_other_workspace")],
            f"expected workspaceId '{WS}', got '{OTHER_WS}'",
            id="lakehouse-workspace",
        ),
        pytest.param(
            [failing("workspace_get", 403)],
            "Get Fabric workspace for FABRIC_WORKSPACE_ID failed: .*403",
            id="workspace-403",
        ),
        pytest.param(
            [VERIFY[0], failing("lakehouse_get", 403)],
            "Get Fabric Lakehouse for FABRIC_LAKEHOUSE_ID failed: .*403",
            id="lakehouse-403",
        ),
        pytest.param(
            [failing("workspace_get", 500)] * 4,
            "Get Fabric workspace for FABRIC_WORKSPACE_ID failed: .*500",
            id="workspace-500",
        ),
    ],
)
def test_a_wrong_target_deletes_nothing(  # type: ignore[no-untyped-def]
    make_ctx, shell, fixtures, error
) -> None:
    transport, ctx = over(make_ctx, fixtures, workspace=(ws := _workspace()))
    with pytest.raises(LoadError, match=error):
        teardown.smoke(ctx, keep_fabric_table=False)
    transport.assert_all_used()
    assert_removed_nothing(transport)
    assert {method for method, _ in sent(transport)} == {"GET"}
    assert ws.genie.trashed == []
    assert ws.schemas.deleted == []
    assert shell.calls == []


def test_a_failed_refresh_stops_the_rest(make_ctx, shell) -> None:  # type: ignore[no-untyped-def]
    failed_refresh = (*REFRESH[:-1], "refresh_result_failure")
    transport, ctx = over(
        make_ctx,
        [
            *VERIFY,
            dfs("head_404", "Files/smoke"),
            dfs("head_found", DBO_TABLE),
            delete(DBO_TABLE),
            dfs("head_404", FLAT_TABLE),
            *[fabric(name) for name in failed_refresh],
        ],
        workspace=(ws := _workspace()),
    )
    with pytest.raises(LoadError, match="Refresh SQL endpoint metadata"):
        teardown.smoke(ctx, keep_fabric_table=False)
    transport.assert_all_used()
    assert sent(transport)[-1] == ("GET", f"/v1/operations/{OPERATION}/result")
    assert ws.genie.trashed == []
    assert ws.schemas.deleted == []
    assert shell.calls == []


@pytest.mark.parametrize(
    ("fixtures", "status"),
    [
        pytest.param([*VERIFY, dfs("head_403", "Files/smoke")], 403, id="403"),
        pytest.param([*VERIFY, *[dfs("head_500", "Files/smoke")] * 4], 500, id="500"),
    ],
)
def test_a_failed_exists_check_raises(  # type: ignore[no-untyped-def]
    make_ctx, shell, monkeypatch, fixtures, status
) -> None:
    # The storage SDK backs off through HttpTransport.sleep, not the replay's.
    monkeypatch.setattr(HttpTransport, "sleep", lambda _self, _seconds: None)
    transport, ctx = over(make_ctx, fixtures, workspace=_workspace())
    with pytest.raises(
        LoadError, match=f"OneLake exists Files/smoke failed: HTTP {status}"
    ):
        teardown.smoke(ctx, keep_fabric_table=False)
    transport.assert_all_used()
    assert shell.calls == []


def test_grep_smoke_and_teardown_use_no_fab_cli() -> None:
    for module in (teardown, smoke):
        source = Path(module.__file__ or "").read_text()
        assert '"fab"' not in source
        assert "fab_exists" not in source


def test_cli_parses_teardown_smoke() -> None:
    parser = cli.build_parser()
    args = parser.parse_args(["teardown", "smoke", "--keep-fabric-table", "-y"])
    assert (args.platform, args.command, args.keep_fabric_table, args.yes) == (
        "teardown",
        "smoke",
        True,
        True,
    )
    assert parser.parse_args(["teardown", "smoke"]).keep_fabric_table is False


# teardown all

ORDER = [
    "smoke",
    "aura delete",
    "federation delete",
    "principals delete",
    "fabric_principals delete",
    "catalogs delete",
    "warehouse delete",
    "workspace delete",
    "capacity delete",
]
CAPACITY_ENV = {
    "AZURE_SUBSCRIPTION_ID": "00000000-0000-0000-0000-000000000001",
    "AZURE_RESOURCE_GROUP": "TestRG",
    "FABRIC_CAPACITY_NAME": "pharmacap",
}


@dataclass
class Steps:
    """The delete steps that ran. A step named in ``fail`` raises."""

    calls: list[str] = field(default_factory=list)
    fail: set[str] = field(default_factory=set)


@pytest.fixture
def steps(monkeypatch) -> Steps:  # type: ignore[no-untyped-def]
    """Replace each delete with a recorder."""
    recorded = Steps()

    def recorder(name: str):  # type: ignore[no-untyped-def]
        def run(ctx, action: str) -> int:  # type: ignore[no-untyped-def]
            assert ctx.assume_yes
            label = f"{name} {action}"
            recorded.calls.append(label)
            if label in recorded.fail:
                raise InfraError(f"{label} broke")
            return 0

        return run

    for module in ("aura", "federation", "principals", "fabric_principals",
                   "catalogs", "warehouse", "workspace", "capacity"):  # fmt: skip
        monkeypatch.setattr(getattr(teardown, module), "run", recorder(module))

    def fake_smoke(ctx, keep_fabric_table: bool) -> int:  # type: ignore[no-untyped-def]
        assert ctx.assume_yes and not keep_fabric_table
        recorded.calls.append("smoke")
        return 0

    monkeypatch.setattr(teardown, "smoke", fake_smoke)
    return recorded


def test_teardown_all_runs_every_delete_in_order(make_ctx, steps, capsys) -> None:  # type: ignore[no-untyped-def]
    ctx = make_ctx({"AURA_INSTANCE_ID": "abc"})
    assert teardown.teardown_all(ctx) == 0
    assert steps.calls == ORDER
    assert "Teardown finished. Check the Azure portal" in capsys.readouterr().err


def test_teardown_all_skips_aura_without_an_instance_id(
    make_ctx, steps, capsys
) -> None:  # type: ignore[no-untyped-def]
    assert teardown.teardown_all(make_ctx()) == 0
    assert "aura delete" not in steps.calls
    assert "AURA_INSTANCE_ID is not set" in capsys.readouterr().err


def test_teardown_all_keeps_going_after_a_failed_step(make_ctx, steps, capsys) -> None:  # type: ignore[no-untyped-def]
    steps.fail.add("federation delete")
    assert teardown.teardown_all(make_ctx({"AURA_INSTANCE_ID": "abc"})) == 1
    assert steps.calls == ORDER
    err = capsys.readouterr().err
    assert "Step failed: OneLake federation: federation delete broke" in err
    assert "Teardown finished with failures: OneLake federation" in err


def capacity(*names: str) -> list[Fixture]:
    return [load_fixture("arm", name) for name in names]


def test_teardown_all_resumes_a_paused_capacity_first(make_ctx, steps) -> None:  # type: ignore[no-untyped-def]
    transport, ctx = over(make_ctx, capacity("capacity_get_paused"), env=CAPACITY_ENV)
    assert teardown.teardown_all(ctx) == 0
    transport.assert_all_used()
    assert steps.calls[0] == "capacity resume"
    assert steps.calls[-1] == "capacity delete"


@pytest.mark.parametrize("name", ["capacity_get", "capacity_get_404"])
def test_teardown_all_resumes_no_active_or_missing_capacity(
    make_ctx, steps, name
) -> None:  # type: ignore[no-untyped-def]
    transport, ctx = over(make_ctx, capacity(name), env=CAPACITY_ENV)
    assert teardown.teardown_all(ctx) == 0
    transport.assert_all_used()
    assert steps.calls[0] == "smoke"
    assert "capacity resume" not in steps.calls


@pytest.mark.parametrize(
    ("names", "status"),
    [
        pytest.param(["capacity_get_403"], 403, id="403"),
        pytest.param(["capacity_get_500"] * 4, 500, id="500"),
    ],
)
def test_a_failed_capacity_read_stops_before_any_delete(  # type: ignore[no-untyped-def]
    make_ctx, steps, names, status
) -> None:
    transport, ctx = over(make_ctx, capacity(*names), env=CAPACITY_ENV)
    with pytest.raises(InfraError, match=str(status)):
        teardown.teardown_all(ctx)
    transport.assert_all_used()
    assert steps.calls == []


def test_capacity_paused_reads_nothing_in_a_dry_run(make_ctx, capsys) -> None:  # type: ignore[no-untyped-def]
    transport, ctx = over(make_ctx, [], env=CAPACITY_ENV, dry_run=True)
    assert teardown._capacity_paused(ctx) is False
    assert transport.received == []
    assert "pharmacap" in capsys.readouterr().err


def test_capacity_paused_is_false_without_the_settings(make_ctx) -> None:  # type: ignore[no-untyped-def]
    for name in CAPACITY_ENV:
        transport, ctx = over(make_ctx, [], env={**CAPACITY_ENV, name: ""})
        assert teardown._capacity_paused(ctx) is False
        assert transport.received == []


def test_teardown_all_goes_on_after_a_onelake_error(  # type: ignore[no-untyped-def]
    make_ctx, steps, monkeypatch, capsys
) -> None:
    monkeypatch.setattr(teardown, "smoke", REAL_SMOKE)
    transport, ctx = over(
        make_ctx,
        [*VERIFY, *VERIFY, dfs("head_403", "Files/smoke")],
        workspace=_workspace(),
    )
    assert teardown.teardown_all(ctx) == 1
    transport.assert_all_used()
    assert steps.calls == [s for s in ORDER if s not in {"smoke", "aura delete"}]
    err = capsys.readouterr().err
    assert (
        "Step failed: Smoke objects: OneLake exists Files/smoke failed: HTTP 403" in err
    )


PAUSED_ENV = {**ENV, **CAPACITY_ENV, "AURA_INSTANCE_ID": "abc"}
SKIP_LINE = "FABRIC_WORKSPACE_ID is not set. Skipping the Fabric target check."


def test_the_mismatch_type_escapes_the_step_handler() -> None:
    # A failed read is a LoadError, so the per-step handler catches it; a
    # mismatch is not, so it stops the teardown.
    assert issubclass(FabricNotFoundError, FabricApiError)
    assert issubclass(FabricApiError, LoadError)
    assert issubclass(FabricApiError, teardown.STEP_ERRORS)
    assert not issubclass(teardown.TargetMismatchError, teardown.STEP_ERRORS)
    # InfraConfigError is a step error, so the settings check runs outside it.
    assert issubclass(InfraConfigError, teardown.STEP_ERRORS)


@pytest.mark.parametrize(
    "case",
    [
        pytest.param(
            (
                [with_body("workspace_get", displayName="other-ws")],
                "Get Fabric workspace for FABRIC_WORKSPACE_ID: "
                "expected displayName 'example-ws', got 'other-ws'",
            ),
            id="workspace-name",
        ),
        pytest.param(
            (
                [VERIFY[0], with_body("lakehouse_get", displayName="other_lh")],
                "Get Fabric Lakehouse for FABRIC_LAKEHOUSE_ID: "
                "expected displayName 'example_lh', got 'other_lh'",
            ),
            id="lakehouse-name",
        ),
        pytest.param(
            (
                [VERIFY[0], fabric("lakehouse_get_other_workspace")],
                "Get Fabric Lakehouse for FABRIC_LAKEHOUSE_ID: "
                f"expected workspaceId '{WS}', got '{OTHER_WS}'",
            ),
            id="lakehouse-workspace",
        ),
    ],
)
def test_teardown_all_stops_on_a_target_mismatch(  # type: ignore[no-untyped-def]
    make_ctx, steps, shell, monkeypatch, case
) -> None:
    fixtures, error = case
    monkeypatch.setattr(teardown, "smoke", REAL_SMOKE)
    transport, ctx = over(
        make_ctx,
        [*capacity("capacity_get_paused"), *fixtures],
        env=PAUSED_ENV,
        workspace=(ws := _workspace()),
    )
    message = (
        "Teardown stopped before any delete. The Fabric target does not match "
        f"the settings. {error}. Nothing was deleted."
    )
    with pytest.raises(InfraError, match=f"^{re.escape(message)}$") as raised:
        teardown.teardown_all(ctx)
    assert type(raised.value) is InfraError
    assert isinstance(raised.value.__cause__, teardown.TargetMismatchError)
    transport.assert_all_used()
    assert_removed_nothing(transport)
    assert steps.calls == ["capacity resume", "capacity suspend"]
    assert ws.genie.trashed == []
    assert ws.schemas.deleted == []
    assert shell.calls == []


@pytest.mark.parametrize(
    "case",
    [
        pytest.param(([failing("workspace_get", 404)], FabricNotFoundError), id="404"),
        pytest.param(([failing("workspace_get", 403)], FabricApiError), id="403"),
        pytest.param(([failing("workspace_get", 500)] * 4, FabricApiError), id="500"),
    ],
)
def test_teardown_all_goes_on_after_a_failed_target_read(  # type: ignore[no-untyped-def]
    make_ctx, steps, monkeypatch, capsys, case
) -> None:
    fixtures, kind = case
    status = int(fixtures[0].response.status)
    raised: list[BaseException] = []
    check = teardown._verify_target

    def spy(ctx, target) -> None:  # type: ignore[no-untyped-def]
        try:
            check(ctx, target)
        except BaseException as err:
            raised.append(err)
            raise

    monkeypatch.setattr(teardown, "_verify_target", spy)
    transport, ctx = over(
        make_ctx, [*capacity("capacity_get_paused"), *fixtures], env=PAUSED_ENV
    )
    assert teardown.teardown_all(ctx) == 1
    transport.assert_all_used()
    assert [type(err) for err in raised] == [kind]
    assert steps.calls == ["capacity resume", *ORDER]
    err = capsys.readouterr().err
    assert (
        "Step failed: Verify Fabric target: "
        "Get Fabric workspace for FABRIC_WORKSPACE_ID failed: "
    ) in err
    assert f"returned {status}" in err
    assert "Teardown finished with failures: Verify Fabric target" in err


@pytest.mark.parametrize(
    "env",
    [
        pytest.param({"AURA_INSTANCE_ID": "abc"}, id="neither"),
        pytest.param(
            {"AURA_INSTANCE_ID": "abc", "FABRIC_WORKSPACE_NAME": "example-ws"},
            id="name-only",
        ),
    ],
)
def test_teardown_all_skips_the_target_check_without_a_workspace_id(  # type: ignore[no-untyped-def]
    make_ctx, steps, capsys, env
) -> None:
    transport, ctx = over(make_ctx, [], env=env)
    assert teardown.teardown_all(ctx) == 0
    assert transport.received == []
    assert steps.calls == ORDER
    assert capsys.readouterr().err.count(SKIP_LINE) == 1


@pytest.mark.parametrize("missing", ["FABRIC_WORKSPACE_NAME", "FABRIC_LAKEHOUSE_ID"])
def test_teardown_all_stops_without_the_workspace_name(  # type: ignore[no-untyped-def]
    make_ctx, steps, shell, missing
) -> None:
    env = {**PAUSED_ENV, missing: ""}
    transport, ctx = over(
        make_ctx,
        capacity("capacity_get_paused"),
        env=env,
        workspace=(ws := _workspace()),
    )
    message = (
        "Teardown stopped before any delete. FABRIC_WORKSPACE_ID is set, so the "
        "Fabric target is checked first. Set these variables in "
        f"{ctx.env_file} (see .env.sample): {missing}. "
        "Nothing was deleted."
    )
    with pytest.raises(InfraConfigError, match=f"^{re.escape(message)}$") as raised:
        teardown.teardown_all(ctx)
    assert type(raised.value) is InfraConfigError
    transport.assert_all_used()
    assert not any("api.fabric" in request.url for request in transport.received)
    assert steps.calls == ["capacity resume", "capacity suspend"]
    assert ws.genie.trashed == []
    assert shell.calls == []


def test_teardown_all_dry_run_prints_the_target_check_first(  # type: ignore[no-untyped-def]
    make_ctx, steps, monkeypatch, capsys
) -> None:
    monkeypatch.setattr(teardown, "smoke", REAL_SMOKE)
    transport, ctx = over(make_ctx, [], env={**ENV, **CAPACITY_ENV}, dry_run=True)
    assert teardown.teardown_all(ctx) == 0
    assert transport.received == []
    err = capsys.readouterr().err
    would = (
        "[dry-run] Would verify target Lakehouse example_lh in workspace "
        "example-ws before any delete."
    )
    verify = (
        f"+ GET {FABRIC}/workspaces/{WS}, then GET {FABRIC}/workspaces/{WS}/"
        f"lakehouses/{LH} # target check"
    )
    first_delete = f"+ DELETE {DFS}/{LH}/Files/smoke?recursive=true"
    assert err.count(would) == 1
    order = [
        err.index("pharmacap"),
        err.index("=== Verify Fabric target"),
        err.index(would),
        err.index(verify),
        err.index("=== Smoke objects"),
        err.index(first_delete),
    ]
    assert order == sorted(order)


def test_teardown_all_needs_the_phrase(make_ctx, asker, steps) -> None:  # type: ignore[no-untyped-def]
    asker.answer = "yes"
    with pytest.raises(InfraError, match="Stopped by user"):
        teardown.teardown_all(make_ctx(assume_yes=False))
    assert "Type 'delete everything'" in asker.prompts[0]
    assert steps.calls == []


def test_teardown_all_asks_once_then_runs(make_ctx, asker, steps) -> None:  # type: ignore[no-untyped-def]
    asker.answer = "delete everything"
    assert teardown.teardown_all(make_ctx(assume_yes=False)) == 0
    assert len(asker.prompts) == 1
    assert steps.calls[0] == "smoke"


def test_teardown_all_refuses_without_a_terminal(make_ctx, steps) -> None:  # type: ignore[no-untyped-def]
    with pytest.raises(InfraError, match="pass --yes"):
        teardown.teardown_all(make_ctx(assume_yes=False, interactive=False))
    assert steps.calls == []


def test_teardown_all_dry_run_asks_nothing(make_ctx, asker, steps, capsys) -> None:  # type: ignore[no-untyped-def]
    ctx = make_ctx(dry_run=True, assume_yes=False)
    assert teardown.teardown_all(ctx) == 0
    assert asker.prompts == []
    assert steps.calls == [s for s in ORDER if s != "aura delete"]
    assert "Would delete the Aura instance once AURA_INSTANCE_ID" in (
        capsys.readouterr().err
    )


def test_cli_parses_teardown_all() -> None:
    args = cli.build_parser().parse_args(["teardown", "all", "--dry-run"])
    assert (args.platform, args.command, args.dry_run) == ("teardown", "all", True)
