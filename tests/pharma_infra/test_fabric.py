"""``pharma-infra fabric`` commands with a fake shell and a fake loader."""

from __future__ import annotations

from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from pharma_infra import cli
from pharma_infra.core.context import Completed, InfraError
from pharma_infra.fabric import capacity, smoke, workspace
from pharma_infra.fabric import load as fabric_load
from pharma_load.engines import EngineError
from pharma_load.manifest import TableSpec
from pharma_load.report import LoadError
from pharma_settings import read_env_file

CAPACITY_ENV = {
    "AZURE_SUBSCRIPTION_ID": "sub",
    "AZURE_RESOURCE_GROUP": "rg",
    "AZURE_LOCATION": "eastus2",
    "FABRIC_CAPACITY_NAME": "pharmacap",
    "FABRIC_CAPACITY_ADMINS": "a@x.com, b@x.com",
}
FABRIC_ENV = {
    "FABRIC_WORKSPACE_NAME": "pharma-ws",
    "FABRIC_WORKSPACE_ID": "ws-id",
    "FABRIC_LAKEHOUSE_ID": "lh-id",
    "FABRIC_SQL_ENDPOINT": "abc.datawarehouse.fabric.microsoft.com",
}
LH = "pharma-ws.Workspace/SUPPLY_DEMO.Lakehouse"
TARGET = [
    "--resource-group",
    "rg",
    "--capacity-name",
    "pharmacap",
    "--subscription",
    "sub",
]


@pytest.fixture
def data_dbo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """An empty stand-in for data/fabric/dbo, so tests never read the real data."""
    folder = tmp_path / "data" / "fabric" / "dbo"
    folder.mkdir(parents=True)
    monkeypatch.setattr(smoke, "DATA_DBO", folder)
    return folder


def _write_xref(folder: Path, rows: int) -> Path:
    path = folder / "MATERIAL_NDC_XREF.parquet"
    table = pa.table(
        {
            "MATERIAL_ID": [f"FG-{i}" for i in range(rows)],
            "NDC": ["99101-0101-05"] * rows,
        }
    )
    pq.write_table(table, path)
    return path


def _exists(*paths: str):  # type: ignore[no-untyped-def]
    """A ``fab exists`` responder that reports only ``paths``."""

    def respond(command: list[str]) -> Completed:
        return Completed(0, "* true\n" if command[2] in paths else "* false\n")

    return respond


# capacity


def test_capacity_create(make_ctx, shell) -> None:  # type: ignore[no-untyped-def]
    shell.responses[("az", "fabric", "capacity", "show")] = Completed(3)
    assert capacity.run(make_ctx(CAPACITY_ENV), "create") == 0
    assert shell.calls[-1] == [
        "az",
        "fabric",
        "capacity",
        "create",
        *TARGET,
        "--location",
        "eastus2",
        "--sku",
        "{name:F2,tier:Fabric}",
        "--administration",
        "{members:[a@x.com,b@x.com]}",
        "--tags",
        "project=semantic-pharma",
    ]


def test_capacity_create_skips_existing(make_ctx, shell) -> None:  # type: ignore[no-untyped-def]
    assert capacity.run(make_ctx(CAPACITY_ENV), "create") == 0
    assert not shell.ran("az", "fabric", "capacity", "create")


def test_capacity_create_needs_admins(make_ctx) -> None:  # type: ignore[no-untyped-def]
    env = {k: v for k, v in CAPACITY_ENV.items() if k != "FABRIC_CAPACITY_ADMINS"}
    with pytest.raises(InfraError, match="FABRIC_CAPACITY_ADMINS"):
        capacity.run(make_ctx(env), "create")


def test_capacity_resume_asks(make_ctx, shell, asker) -> None:  # type: ignore[no-untyped-def]
    capacity.run(make_ctx(CAPACITY_ENV, assume_yes=False), "resume")
    assert asker.prompts == [
        "Resume Fabric capacity pharmacap? Billing restarts. Type yes to continue: "
    ]
    assert shell.calls == [["az", "fabric", "capacity", "resume", *TARGET]]


def test_capacity_suspend_does_not_ask(make_ctx, shell, asker) -> None:  # type: ignore[no-untyped-def]
    capacity.run(make_ctx(CAPACITY_ENV, assume_yes=False), "suspend")
    assert asker.prompts == []
    assert shell.calls == [["az", "fabric", "capacity", "suspend", *TARGET]]


def test_capacity_show_reads_the_top_level_state(make_ctx, shell) -> None:  # type: ignore[no-untyped-def]
    assert capacity.run(make_ctx(CAPACITY_ENV), "show") == 0
    query = shell.calls[-1][shell.calls[-1].index("--query") + 1]
    assert "state:state" in query
    assert "properties" not in query


def test_capacity_delete_missing(make_ctx, shell) -> None:  # type: ignore[no-untyped-def]
    shell.responses[("az", "fabric", "capacity", "show")] = Completed(3)
    assert capacity.run(make_ctx(CAPACITY_ENV), "delete") == 0
    assert not shell.ran("az", "fabric", "capacity", "delete")


def test_capacity_delete(make_ctx, shell) -> None:  # type: ignore[no-untyped-def]
    assert capacity.run(make_ctx(CAPACITY_ENV), "delete") == 0
    assert shell.calls[-1] == ["az", "fabric", "capacity", "delete", *TARGET, "--yes"]


# workspace


def test_workspace_create(make_ctx, shell, capsys, tmp_path) -> None:  # type: ignore[no-untyped-def]
    shell.responses[("fab", "exists")] = _exists()
    shell.responses[("fab", "get")] = lambda command: Completed(
        0, f'"{command[-1]}-value"\n'
    )
    env = {**FABRIC_ENV, "FABRIC_CAPACITY_NAME": "pharmacap"}
    assert workspace.run(make_ctx(env), "create") == 0
    assert [
        "fab",
        "mkdir",
        "pharma-ws.Workspace",
        "-P",
        "capacityName=pharmacap",
    ] in shell.calls
    assert ["fab", "mkdir", LH, "-P", "enableSchemas=true"] in shell.calls
    out = capsys.readouterr().out
    assert "FABRIC_WORKSPACE_ID=id-value" in out
    assert (
        "FABRIC_SQL_ENDPOINT=properties.sqlEndpointProperties.connectionString-value"
        in out
    )
    saved = read_env_file(tmp_path / ".env")
    assert saved["FABRIC_WORKSPACE_ID"] == "id-value"
    assert saved["FABRIC_LAKEHOUSE_ID"] == "id-value"


def test_workspace_show_writes_nothing(make_ctx, shell, tmp_path) -> None:  # type: ignore[no-untyped-def]
    assert workspace.run(make_ctx(FABRIC_ENV), "show") == 0
    assert not (tmp_path / ".env").exists()


def test_workspace_create_is_idempotent(make_ctx, shell) -> None:  # type: ignore[no-untyped-def]
    shell.responses[("fab", "exists")] = _exists("pharma-ws.Workspace", LH)
    env = {**FABRIC_ENV, "FABRIC_CAPACITY_NAME": "pharmacap"}
    workspace.run(make_ctx(env), "create")
    assert not shell.ran("fab", "mkdir")


def test_workspace_delete(make_ctx, shell) -> None:  # type: ignore[no-untyped-def]
    shell.responses[("fab", "exists")] = _exists("pharma-ws.Workspace")
    assert workspace.run(make_ctx(FABRIC_ENV), "delete") == 0
    assert shell.calls[-1] == ["fab", "rm", "pharma-ws.Workspace", "-f"]


# smoke load


class FakeLoader:
    def __init__(self) -> None:
        self.uploads: list[tuple[Path, str]] = []
        self.loads: list[tuple[str, str]] = []
        self.refreshes = 0
        self.verified_targets: list[tuple[str, str]] = []

    def verify_target(self, workspace: str, lakehouse: str) -> None:
        self.verified_targets.append((workspace, lakehouse))

    def file_url(self, relative_path: str) -> str:
        return f"https://onelake/ws-id/lh-id/{relative_path}"

    def load_url(self, table: TableSpec) -> str:
        return f"https://api/schemas/{table.schema}/tables/{table.name}/load?beta=True"

    def upload(self, local: Path, relative_path: str) -> None:
        self.uploads.append((local, relative_path))

    def load_table(self, table: TableSpec, relative_path: str) -> None:
        self.loads.append((table.qualified_name, relative_path))

    def refresh_url(self, sql_endpoint_id: str) -> str:
        return f"https://api/sqlEndpoints/{sql_endpoint_id}/refreshMetadata"

    def refresh_metadata(self) -> list[dict[str, object]]:
        self.refreshes += 1
        return [{"tableName": "MATERIAL_NDC_XREF", "status": "Success"}]


def test_smoke_load_api(make_ctx, shell, data_dbo, capsys) -> None:  # type: ignore[no-untyped-def]
    parquet = _write_xref(data_dbo, 85)
    shell.responses[("fab", "exists")] = _exists(f"{LH}/Tables/dbo/MATERIAL_NDC_XREF")
    loader = FakeLoader()
    ctx = make_ctx(FABRIC_ENV)
    assert smoke.smoke_load(ctx, "api", lambda *_: loader) == 0  # type: ignore[arg-type,return-value]
    remote = "Files/smoke/MATERIAL_NDC_XREF.parquet"
    assert loader.verified_targets == [("pharma-ws", "SUPPLY_DEMO")]
    assert loader.uploads == [(parquet, remote)]
    assert loader.loads == [("SUPPLY_DEMO.dbo.MATERIAL_NDC_XREF", remote)]
    assert loader.refreshes == 1
    out = capsys.readouterr().out
    assert "RESULT PASS: Table landed in dbo" in out
    assert "RESULT INFO: Refreshed the SQL endpoint metadata for 1 tables" in out
    assert len(list(ctx.log_dir.glob("fabric_smoke_load_*.log"))) == 1


def test_smoke_load_api_verifies_before_writing(  # type: ignore[no-untyped-def]
    make_ctx, data_dbo, monkeypatch
) -> None:
    _write_xref(data_dbo, 5)
    loader = FakeLoader()

    def fail_verification(workspace: str, lakehouse: str) -> None:
        assert (workspace, lakehouse) == ("pharma-ws", "PILOT_SUPPLY")
        raise LoadError("Fabric target mismatch")

    monkeypatch.setattr(loader, "verify_target", fail_verification)
    env = {**FABRIC_ENV, "FABRIC_LAKEHOUSE_NAME": "PILOT_SUPPLY"}
    with pytest.raises(LoadError, match="Fabric target mismatch"):
        smoke.smoke_load(make_ctx(env), "api", lambda *_: loader)  # type: ignore[arg-type,return-value]

    assert loader.uploads == []
    assert loader.loads == []
    assert loader.refreshes == 0


def test_smoke_load_reports_table_outside_dbo(
    make_ctx, shell, data_dbo, capsys
) -> None:  # type: ignore[no-untyped-def]
    _write_xref(data_dbo, 5)
    shell.responses[("fab", "exists")] = _exists(f"{LH}/Tables/MATERIAL_NDC_XREF")
    ctx = make_ctx(FABRIC_ENV)
    assert smoke.smoke_load(ctx, "api", lambda *_: FakeLoader()) == 1  # type: ignore[arg-type,return-value]
    assert "landed outside a schema" in capsys.readouterr().out


def test_smoke_load_fab_reports_schema_failure(
    make_ctx, shell, data_dbo, capsys
) -> None:  # type: ignore[no-untyped-def]
    parquet = _write_xref(data_dbo, 5)
    shell.responses[("fab", "exists")] = _exists()
    shell.responses[("fab", "table", "load")] = Completed(1)
    assert smoke.smoke_load(make_ctx(FABRIC_ENV), "fab") == 1
    assert ["fab", "mkdir", f"{LH}/Files/smoke"] in shell.calls
    remote = f"{LH}/Files/smoke/MATERIAL_NDC_XREF.parquet"
    assert ["fab", "cp", str(parquet), remote, "-f"] in shell.calls
    assert "fabric-cli issue #279" in capsys.readouterr().out


def test_smoke_load_writes_smoke_file_when_data_is_missing(
    make_ctx, shell, data_dbo
) -> None:  # type: ignore[no-untyped-def]
    ctx = make_ctx(FABRIC_ENV, dry_run=True)
    assert smoke.smoke_load(ctx, "api") == 0
    assert shell.calls == []


def test_smoke_load_other_table_needs_data(make_ctx, data_dbo) -> None:  # type: ignore[no-untyped-def]
    ctx = make_ctx({**FABRIC_ENV, "FABRIC_SMOKE_TABLE": "BOM"})
    with pytest.raises(InfraError, match="only MATERIAL_NDC_XREF"):
        smoke.smoke_load(ctx, "api", lambda *_: FakeLoader())  # type: ignore[arg-type,return-value]


def test_smoke_load_dry_run_uses_the_real_loader_urls(
    make_ctx, shell, data_dbo, capsys
) -> None:  # type: ignore[no-untyped-def]
    _write_xref(data_dbo, 5)
    assert smoke.smoke_load(make_ctx(FABRIC_ENV, dry_run=True), "api") == 0
    assert shell.calls == []
    err = capsys.readouterr().err
    assert (
        "+ POST https://api.fabric.microsoft.com/v1/workspaces/ws-id/lakehouses/lh-id/"
        "schemas/dbo/tables/MATERIAL_NDC_XREF/load?beta=True" in err
    )
    assert (
        "+ POST https://api.fabric.microsoft.com/v1/workspaces/ws-id/sqlEndpoints/"
        "%3Csql-endpoint-id%3E/refreshMetadata" in err
    )


# smoke T-SQL


CTE_REJECTED = EngineError(
    "Msg 15815: Recursive CTEs are unsupported in this version of Synapse SQL"
)


@pytest.fixture
def tsql_engine(make_engine):  # type: ignore[no-untyped-def]
    """A FakeEngine for smoke-tsql with the given counts and CTE answer."""

    def build(total: int, dashed: int, digits: int, cte: object = CTE_REJECTED):  # type: ignore[no-untyped-def]
        return make_engine(
            [
                ("WITH walk", cte),
                ("AS NDC11", [("FG-1", "99101-0101-05", "99101010105")]),
                ("LIKE", [(dashed,)]),
                ("LEN(", [(digits,)]),
                ("COUNT(*)", [(total,)]),
            ]
        )

    return build


def test_smoke_tsql_pass_with_rows_from_parquet(
    make_ctx, tsql_engine, data_dbo, capsys
) -> None:  # type: ignore[no-untyped-def]
    _write_xref(data_dbo, 85)
    engine = tsql_engine(85, 85, 85)
    assert smoke.smoke_tsql(make_ctx(FABRIC_ENV), engine.connect) == 0
    out = capsys.readouterr().out
    assert "RESULT PASS: Recursive CTE rejected" in out
    assert "RESULT PASS: All 85 NDC values are dashed" in out
    assert len(engine.queries) == 5


def test_smoke_tsql_env_overrides_expected_rows(
    make_ctx, tsql_engine, data_dbo
) -> None:  # type: ignore[no-untyped-def]
    _write_xref(data_dbo, 85)
    ctx = make_ctx({**FABRIC_ENV, "FABRIC_SMOKE_EXPECTED_ROWS": "5"})
    assert smoke.smoke_tsql(ctx, tsql_engine(85, 85, 85).connect) == 1


def test_smoke_tsql_fails_when_cte_runs(
    make_ctx, tsql_engine, data_dbo, capsys
) -> None:  # type: ignore[no-untyped-def]
    engine = tsql_engine(5, 5, 5, cte=[(1,), (2,), (3,)])
    assert smoke.smoke_tsql(make_ctx(FABRIC_ENV), engine.connect) == 1
    assert "The trap no longer holds" in capsys.readouterr().out


def test_smoke_tsql_fails_on_another_cte_error(
    make_ctx, tsql_engine, data_dbo, capsys
) -> None:  # type: ignore[no-untyped-def]
    engine = tsql_engine(5, 5, 5, cte=EngineError("Invalid object name"))
    assert smoke.smoke_tsql(make_ctx(FABRIC_ENV), engine.connect) == 1
    assert "different message" in capsys.readouterr().out


def test_smoke_tsql_reports_undashed_ndc(
    make_ctx, tsql_engine, data_dbo, capsys
) -> None:  # type: ignore[no-untyped-def]
    engine = tsql_engine(5, 3, 5)
    assert smoke.smoke_tsql(make_ctx(FABRIC_ENV), engine.connect) == 1
    out = capsys.readouterr().out
    assert "rows=5 dashed=3 eleven_digits_after_replace=5 expected_rows=5" in out


def test_smoke_tsql_dry_run_connects_to_nothing(make_ctx, data_dbo, capsys) -> None:  # type: ignore[no-untyped-def]
    def fail(env: object) -> object:
        raise AssertionError("dry run must not connect")

    ctx = make_ctx(FABRIC_ENV, dry_run=True)
    assert smoke.smoke_tsql(ctx, fail) == 0  # type: ignore[arg-type]
    assert "+ run infra/fabric/sql/tsql_recursive_cte.sql" in capsys.readouterr().err


def test_expected_smoke_rows(make_ctx, data_dbo) -> None:  # type: ignore[no-untyped-def]
    assert smoke.expected_smoke_rows(make_ctx()) == (5, "the five-row smoke file")
    path = _write_xref(data_dbo, 85)
    assert smoke.expected_smoke_rows(make_ctx()) == (85, str(path))
    with pytest.raises(InfraError, match="not a number"):
        smoke.expected_smoke_rows(make_ctx({"FABRIC_SMOKE_EXPECTED_ROWS": "x"}))
    with pytest.raises(InfraError, match=r"BOM\.parquet does not exist"):
        smoke.expected_smoke_rows(make_ctx(), "BOM")


# full load


def test_load_runs_pharma_load_then_verify(make_ctx) -> None:  # type: ignore[no-untyped-def]
    calls: list[list[str]] = []

    def fake_pharma_load(argv: list[str], clients: object) -> int:
        calls.append(argv)
        return 0

    manifest = Path("data/manifest.json")
    ctx = make_ctx(FABRIC_ENV)
    assert fabric_load.run(ctx, manifest, "api", run_pharma_load=fake_pharma_load) == 0
    assert calls == [
        ["fabric", "--manifest", "data/manifest.json", "--method", "api"],
        ["verify", "--manifest", "data/manifest.json", "--platform", "fabric"],
    ]


def test_load_stops_when_the_load_fails(make_ctx) -> None:  # type: ignore[no-untyped-def]
    calls: list[list[str]] = []

    def fake_pharma_load(argv: list[str], clients: object) -> int:
        calls.append(argv)
        return 2

    ctx = make_ctx(FABRIC_ENV)
    assert (
        fabric_load.run(ctx, Path("m.json"), "api", run_pharma_load=fake_pharma_load)
        == 2
    )
    assert [call[0] for call in calls] == ["fabric"]


def test_load_dry_run_calls_nothing(make_ctx) -> None:  # type: ignore[no-untyped-def]
    def fail(*_: object) -> int:
        raise AssertionError("dry run must not load")

    ctx = make_ctx(dry_run=True)
    assert (
        fabric_load.run(ctx, Path("m.json"), "api", verify=False, run_pharma_load=fail)
        == 0
    )


# CLI


def test_cli_parses_flags_after_the_command() -> None:
    args = cli.build_parser().parse_args(
        ["fabric", "capacity", "resume", "--yes", "--dry-run"]
    )
    assert (args.command, args.action, args.yes, args.dry_run) == (
        "capacity",
        "resume",
        True,
        True,
    )
    assert cli.build_parser().parse_args(["fabric", "smoke-load"]).method == "api"
    load = cli.build_parser().parse_args(["fabric", "load"])
    assert (load.manifest, load.method, load.no_verify) == (
        Path("data/manifest.json"),
        "api",
        False,
    )
    with pytest.raises(SystemExit):
        cli.build_parser().parse_args(["fabric", "capacity", "pause"])


def test_cli_reports_missing_settings(make_ctx, capsys) -> None:  # type: ignore[no-untyped-def]
    code = cli.main(["fabric", "capacity", "show"], lambda **_: make_ctx())
    assert code == 2
    err = capsys.readouterr().err
    assert "ERROR: Set these variables in " in err
    assert ".env (see .env.sample): AZURE_SUBSCRIPTION_ID" in err


def test_cli_exits_1_when_a_command_fails(make_ctx, shell, capsys) -> None:  # type: ignore[no-untyped-def]
    shell.responses[("az", "fabric", "capacity", "suspend")] = Completed(1)
    code = cli.main(
        ["fabric", "capacity", "suspend"], lambda **_: make_ctx(CAPACITY_ENV)
    )
    assert code == 1
    assert "ERROR: az failed with exit code 1" in capsys.readouterr().err
