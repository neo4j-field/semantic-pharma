"""``pharma-infra teardown smoke`` with a fake shell and a fake SDK client."""

from __future__ import annotations

import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from databricks.sdk.errors import NotFound
from databricks.sdk.service.dashboards import GenieListSpacesResponse, GenieSpace

from pharma_infra import cli, teardown
from pharma_infra.core.context import Completed, InfraError

ENV = {"FABRIC_WORKSPACE_NAME": "ws", "GENIE_PARENT_PATH": "/Shared/smoke"}
LH = "ws.Workspace/SUPPLY_DEMO.Lakehouse"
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


def _fab_exists(shell, *paths: str) -> None:  # type: ignore[no-untyped-def]
    for path in paths:
        shell.responses[("fab", "exists", path)] = Completed(0, "* true\n")


def test_teardown_smoke_removes_every_object(make_ctx, shell, capsys) -> None:  # type: ignore[no-untyped-def]
    _fab_exists(shell, f"{LH}/Files/smoke", f"{LH}/Tables/dbo/MATERIAL_NDC_XREF")
    ws = _workspace()
    assert teardown.smoke(make_ctx(ENV, workspace=ws), keep_fabric_table=False) == 0
    removed = [call[2] for call in shell.calls if call[:2] == ["fab", "rm"]]
    assert removed == [f"{LH}/Files/smoke", f"{LH}/Tables/dbo/MATERIAL_NDC_XREF"]
    assert shell.ran("fab", "exists", f"{LH}/Tables/MATERIAL_NDC_XREF")
    assert ws.genie.trashed == ["a"]
    assert ws.schemas.deleted == [("pharma_demo.p1_smoke", True)]
    assert shell.calls[-1] == ["rm", "-rf", WORK_DIR]
    err = capsys.readouterr().err
    assert "Remove the smoke files, the smoke Genie space in /Shared/smoke" in err
    assert "Smoke cleanup finished. Logs kept in" in err


def test_teardown_smoke_keeps_the_fabric_table(make_ctx, shell, capsys) -> None:  # type: ignore[no-untyped-def]
    _fab_exists(shell, f"{LH}/Files/smoke", f"{LH}/Tables/dbo/MATERIAL_NDC_XREF")
    ctx = make_ctx({**ENV, "FABRIC_SMOKE_TABLE": "BOM"}, workspace=_workspace())
    assert teardown.smoke(ctx, keep_fabric_table=True) == 0
    assert not any("Tables" in " ".join(call) for call in shell.calls)
    assert "The Fabric table is kept." in capsys.readouterr().err


def test_teardown_smoke_skips_what_is_gone(make_ctx, shell) -> None:  # type: ignore[no-untyped-def]
    ws = _workspace(schema_exists=False)
    ws.genie.spaces = []
    assert teardown.smoke(make_ctx(ENV, workspace=ws), keep_fabric_table=False) == 0
    assert not shell.ran("fab", "rm")
    assert ws.genie.trashed == []
    assert ws.schemas.deleted == []
    assert shell.ran("rm", "-rf", WORK_DIR)


def test_teardown_smoke_stops_when_refused(make_ctx, shell, asker) -> None:  # type: ignore[no-untyped-def]
    asker.answer = "no"
    ws = _workspace()
    ctx = make_ctx(ENV, workspace=ws, assume_yes=False)
    with pytest.raises(InfraError, match="Stopped by user"):
        teardown.smoke(ctx, keep_fabric_table=False)
    assert "--keep-fabric-table" in asker.prompts[0]
    assert shell.calls == []
    assert ws.genie.trashed == []


def test_teardown_smoke_does_not_trash_without_a_parent(make_ctx, capsys) -> None:  # type: ignore[no-untyped-def]
    ws = _workspace()
    ctx = make_ctx({**ENV, "GENIE_PARENT_PATH": ""}, workspace=ws)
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
    assert teardown.smoke(make_ctx(ENV, workspace=ws), keep_fabric_table=True) == 0
    assert ws.genie.trashed == []
    assert "multiple matching Genie spaces" in capsys.readouterr().err


def test_teardown_smoke_dry_run_calls_nothing(make_ctx, shell, capsys) -> None:  # type: ignore[no-untyped-def]
    ctx = make_ctx(ENV, dry_run=True)
    assert teardown.smoke(ctx, keep_fabric_table=False) == 0
    assert shell.calls == []
    err = capsys.readouterr().err
    for line in (
        f"+ fab rm {LH}/Files/smoke -f",
        f"+ fab rm {LH}/Tables/dbo/MATERIAL_NDC_XREF -f",
        f"+ fab rm {LH}/Tables/MATERIAL_NDC_XREF -f",
        "+ genie trash-space <space-id>",
        "+ schemas delete pharma_demo.p1_smoke --force",
        f"+ rm -rf {WORK_DIR}",
    ):
        assert line in err


def test_teardown_smoke_needs_the_workspace_name(make_ctx) -> None:  # type: ignore[no-untyped-def]
    with pytest.raises(InfraError, match="FABRIC_WORKSPACE_NAME"):
        teardown.smoke(make_ctx(), keep_fabric_table=False)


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
    "AZURE_SUBSCRIPTION_ID": "sub",
    "AZURE_RESOURCE_GROUP": "rg",
    "FABRIC_CAPACITY_NAME": "cap",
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


def test_teardown_all_resumes_a_paused_capacity_first(make_ctx, shell, steps) -> None:  # type: ignore[no-untyped-def]
    shell.responses[("az", "fabric", "capacity", "show")] = Completed(0, "Paused\n")
    assert teardown.teardown_all(make_ctx(CAPACITY_ENV)) == 0
    assert steps.calls[0] == "capacity resume"
    assert steps.calls[-1] == "capacity delete"


def test_teardown_all_leaves_an_active_capacity_alone(make_ctx, shell, steps) -> None:  # type: ignore[no-untyped-def]
    shell.responses[("az", "fabric", "capacity", "show")] = Completed(0, "Active\n")
    teardown.teardown_all(make_ctx(CAPACITY_ENV))
    assert "capacity resume" not in steps.calls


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
