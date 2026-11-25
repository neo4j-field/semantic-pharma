"""``pharma-infra fabric smoke-load`` and ``smoke-tsql`` with fakes.

Rules for the smoke load:

- It needs no ``fab`` CLI and has no ``--method`` flag. The loader uploads,
  loads and refreshes.
- It then waits for the table and checks where it landed through OneLake:
  list ``Tables`` and ``Tables/dbo``, then ``exists`` on ``Tables/dbo/<t>``
  and ``Tables/<t>``. Every read goes through ``ctx.read`` with a label that
  names the REST call, and a failed read raises ``OneLakeError``.
- After a PASS it prints the columns from the OneLake table API. That read is
  information only: a 403, a 500, ``columns: null`` or an empty list logs a
  warning with the status or the error, prints no column list, and the
  smoke load still passes.
- A dry run prints a label for each REST call and sends no request.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from azure.core.pipeline.transport import HttpTransport

from pharma_infra import cli
from pharma_infra.core.context import Context, InfraError
from pharma_infra.fabric import smoke
from pharma_load.azure_auth import AzureAuth
from pharma_load.engines import EngineError
from pharma_load.manifest import TableSpec
from pharma_load.onelake import OneLakeError
from pharma_load.report import LoadError

from ..azure_replay import Fixture, ReplayTransport, StaticCredential, load_fixture
from ..pharma_load.fabric_replay import BASE
from ..pharma_load.fabric_replay import LH as FABRIC_LH
from ..pharma_load.fabric_replay import WS as FABRIC_WS
from .conftest import ContextFactory

# The ids the dfs and onelake_table fixtures were written for.
WS = "11111111-1111-1111-1111-111111111111"
LH = "22222222-2222-2222-2222-222222222222"
FABRIC_ENV = {
    "FABRIC_WORKSPACE_NAME": "pharma-ws",
    "FABRIC_WORKSPACE_ID": WS,
    "FABRIC_LAKEHOUSE_ID": LH,
    "FABRIC_SQL_ENDPOINT": "abc.datawarehouse.fabric.microsoft.com",
}
TABLE = "table_a"
SMOKE_ENV = {**FABRIC_ENV, "FABRIC_SMOKE_TABLE": TABLE}
DFS = f"https://onelake.dfs.fabric.microsoft.com/{WS}"
BLOB = f"https://onelake.blob.fabric.microsoft.com/{WS}"
# The storage SDK and azure-core both try a 500 once and retry it 3 times.
ATTEMPTS_ON_500 = 4


def dfs(name: str, path: str | None = None) -> Fixture:
    """A dfs fixture, served for the Lakehouse ``path`` when one is given."""
    fixture = load_fixture("dfs", name)
    if path is None:
        return fixture
    parts = urlsplit(fixture.request.url)
    prefix = f"/{WS}/{LH}/"
    assert parts.path.startswith(prefix), fixture.request.url
    url = parts._replace(path=prefix + path).geturl()
    request = fixture.request.model_copy(update={"url": url})
    return fixture.model_copy(update={"request": request})


def fabric(name: str) -> Fixture:
    """A Fabric fixture, moved to the workspace and Lakehouse ids of the dfs ones."""
    text = load_fixture("fabric", name).model_dump_json()
    return Fixture.model_validate_json(
        text.replace(FABRIC_WS, WS).replace(FABRIC_LH, LH)
    )


def table_api(name: str, body: object = "keep") -> Fixture:
    data = load_fixture("onelake_table", name).model_dump(mode="json")
    if body != "keep":
        data["response"]["body"] = body
    return Fixture.model_validate(data)


def sent(transport: ReplayTransport) -> list[tuple[str, str]]:
    return [(r.method, urlsplit(r.url).path) for r in transport.received]


@pytest.fixture
def no_backoff(monkeypatch: pytest.MonkeyPatch) -> None:
    """Skip the SDK retry backoff, which sleeps through ``HttpTransport.sleep``."""
    monkeypatch.setattr(HttpTransport, "sleep", lambda _self, _seconds: None)


@pytest.fixture
def data_dbo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """An empty stand-in for data/fabric/dbo, so tests never read the real data."""
    folder = tmp_path / "data" / "fabric" / "dbo"
    folder.mkdir(parents=True)
    monkeypatch.setattr(smoke, "DATA_DBO", folder)
    return folder


def _write_xref(folder: Path, rows: int, name: str = "MATERIAL_NDC_XREF") -> Path:
    path = folder / f"{name}.parquet"
    table = pa.table(
        {
            "MATERIAL_ID": [f"FG-{i}" for i in range(rows)],
            "NDC": ["99101-0101-05"] * rows,
        }
    )
    pq.write_table(table, path)
    return path


# smoke load


class FakeLoader:
    def __init__(self) -> None:
        self.uploads: list[tuple[Path, str]] = []
        self.loads: list[tuple[str, str]] = []
        self.refreshes = 0
        self.verified_targets: list[tuple[str, str]] = []

    def verify_target(self, workspace: str, lakehouse: str) -> None:
        self.verified_targets.append((workspace, lakehouse))

    def upload(self, local: Path, relative_path: str) -> None:
        self.uploads.append((local, relative_path))

    def load_table(self, table: TableSpec, relative_path: str) -> None:
        self.loads.append((table.qualified_name, relative_path))

    def refresh_metadata(self) -> list[dict[str, object]]:
        self.refreshes += 1
        return [{"tableName": TABLE, "status": "Success"}]


DBO_TABLE = f"Tables/dbo/{TABLE}"
FLAT_TABLE = f"Tables/{TABLE}"
LISTS = (dfs("list_tables"), dfs("list_tables_dbo"), dfs("list_tables_dbo_page2"))
# The wait finds the table in dbo, then the landing check lists and finds it.
LANDED_IN_DBO = (dfs("head_found", DBO_TABLE), *LISTS, dfs("head_found", DBO_TABLE))


def over(
    make_ctx: ContextFactory,
    transport: ReplayTransport,
    **kwargs: Any,  # noqa: ANN401
) -> Context:
    auth = AzureAuth(StaticCredential(), transport)
    return make_ctx(kwargs.pop("env", SMOKE_ENV), azure=auth, **kwargs)


def test_smoke_load_api(make_ctx, shell, data_dbo, capsys) -> None:  # type: ignore[no-untyped-def]
    parquet = _write_xref(data_dbo, 85, TABLE)
    transport = ReplayTransport([*LANDED_IN_DBO, table_api("get_table")])
    loader = FakeLoader()
    ctx = over(make_ctx, transport)
    assert smoke.smoke_load(ctx, lambda *_: loader) == 0  # type: ignore[arg-type,return-value]
    remote = f"Files/smoke/{TABLE}.parquet"
    assert loader.verified_targets == [("pharma-ws", "SUPPLY_DEMO")]
    assert loader.uploads == [(parquet, remote)]
    assert loader.loads == [(f"SUPPLY_DEMO.dbo.{TABLE}", remote)]
    assert loader.refreshes == 1
    blob = f"/{WS}/{LH}/{DBO_TABLE}"
    assert sent(transport) == [
        ("HEAD", blob),
        ("GET", f"/{WS}"),
        ("GET", f"/{WS}"),
        ("GET", f"/{WS}"),
        ("HEAD", blob),
        ("GET", f"/delta/{WS}/{LH}/api/2.1/unity-catalog/tables/{LH}.dbo.{TABLE}"),
    ]
    transport.assert_all_used()
    assert shell.calls == []
    captured = capsys.readouterr()
    assert "RESULT PASS: Table landed in dbo as Tables/dbo/table_a" in captured.out
    assert (
        "RESULT INFO: Refreshed the SQL endpoint metadata for 1 tables" in captured.out
    )
    for line in (
        "Tables: dbo",
        "Tables/dbo: table_a, table_b, table_c",
        "Columns of dbo.table_a:",
        "  0 MATERIAL_ID string NOT NULL",
        "  1 NDC string NULL",
        f"+ GET {DFS}?resource=filesystem&directory={LH}/Tables/dbo&recursive=false",
        f"+ HEAD {BLOB}/{LH}/{DBO_TABLE} # existence check",
        f"+ GET {BASE}/workspaces/{WS}, then GET {BASE}/workspaces/{WS}/"
        f"lakehouses/{LH} # target check",
        "+ GET https://onelake.table.fabric.microsoft.com/delta/"
        f"{WS}/{LH}/api/2.1/unity-catalog/tables/{LH}.dbo.{TABLE}",
    ):
        assert line in captured.err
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
        smoke.smoke_load(make_ctx(env), lambda *_: loader)  # type: ignore[arg-type,return-value]

    assert loader.uploads == []
    assert loader.loads == []
    assert loader.refreshes == 0


def test_smoke_load_reports_table_outside_dbo(make_ctx, data_dbo, capsys) -> None:  # type: ignore[no-untyped-def]
    _write_xref(data_dbo, 5, TABLE)
    transport = ReplayTransport(
        [
            dfs("head_404", DBO_TABLE),
            dfs("head_found", FLAT_TABLE),
            *LISTS,
            dfs("head_404", DBO_TABLE),
            dfs("head_found", FLAT_TABLE),
        ]
    )
    ctx = over(make_ctx, transport)
    assert smoke.smoke_load(ctx, lambda *_: FakeLoader()) == 1  # type: ignore[arg-type,return-value]
    transport.assert_all_used()
    captured = capsys.readouterr()
    assert "landed outside a schema at Tables/table_a" in captured.out
    assert "Columns of" not in captured.err


def test_smoke_load_reports_a_missing_table(make_ctx, data_dbo, capsys) -> None:  # type: ignore[no-untyped-def]
    _write_xref(data_dbo, 5, TABLE)
    poll = (dfs("head_404", DBO_TABLE), dfs("head_404", FLAT_TABLE))
    transport = ReplayTransport([*poll * smoke.LANDING_POLLS, *LISTS, *poll])
    ctx = over(make_ctx, transport)
    assert smoke.smoke_load(ctx, lambda *_: FakeLoader()) == 1  # type: ignore[arg-type,return-value]
    transport.assert_all_used()
    assert len(transport.received) == 2 * smoke.LANDING_POLLS + len(LISTS) + 2
    captured = capsys.readouterr()
    assert "RESULT FAIL: Table not found under Tables/dbo or Tables." in captured.out
    assert "Columns of" not in captured.err


@pytest.mark.parametrize(
    ("fixtures", "reason"),
    [
        pytest.param([table_api("get_table_403")], "HTTP 403", id="403"),
        pytest.param(
            [table_api("get_table_500")] * ATTEMPTS_ON_500, "HTTP 500", id="500"
        ),
        pytest.param(
            [table_api("get_table", {"name": TABLE, "columns": None})],
            "the response has no columns",
            id="null",
        ),
        pytest.param(
            [table_api("get_table", {"name": TABLE, "columns": []})],
            "the response has no columns",
            id="empty",
        ),
    ],
)
@pytest.mark.usefixtures("no_backoff")
def test_a_failed_schema_read_warns_and_goes_on(  # type: ignore[no-untyped-def]
    make_ctx, data_dbo, capsys, fixtures, reason
) -> None:
    _write_xref(data_dbo, 5, TABLE)
    transport = ReplayTransport([*LANDED_IN_DBO, *fixtures])
    ctx = over(make_ctx, transport)
    assert smoke.smoke_load(ctx, lambda *_: FakeLoader()) == 0  # type: ignore[arg-type,return-value]
    transport.assert_all_used()
    captured = capsys.readouterr()
    assert "RESULT PASS: Table landed in dbo" in captured.out
    assert "WARN: The schema read for dbo.table_a failed: " in captured.err
    assert reason in captured.err
    assert "Columns of" not in captured.err


@pytest.mark.parametrize(
    ("fixtures", "call", "status"),
    [
        pytest.param([dfs("head_403", DBO_TABLE)], "exists", 403, id="exists-403"),
        pytest.param(
            [dfs("head_500", DBO_TABLE)] * ATTEMPTS_ON_500,
            "exists",
            500,
            id="exists-500",
        ),
        pytest.param(
            [dfs("head_found", DBO_TABLE), dfs("list_403")], "list", 403, id="list-403"
        ),
        pytest.param(
            [dfs("head_found", DBO_TABLE), *[dfs("list_500")] * ATTEMPTS_ON_500],
            "list",
            500,
            id="list-500",
        ),
    ],
)
@pytest.mark.usefixtures("no_backoff")
def test_a_failed_onelake_read_raises(  # type: ignore[no-untyped-def]
    make_ctx, data_dbo, fixtures, call, status
) -> None:
    _write_xref(data_dbo, 5, TABLE)
    transport = ReplayTransport(fixtures)
    ctx = over(make_ctx, transport)
    with pytest.raises(OneLakeError, match=f"OneLake {call} .* failed: HTTP {status}"):
        smoke.smoke_load(ctx, lambda *_: FakeLoader())  # type: ignore[arg-type,return-value]
    transport.assert_all_used()


def test_smoke_load_writes_smoke_file_when_data_is_missing(
    make_ctx, shell, data_dbo
) -> None:  # type: ignore[no-untyped-def]
    ctx = make_ctx(FABRIC_ENV, dry_run=True)
    assert smoke.smoke_load(ctx) == 0
    assert shell.calls == []


def test_smoke_load_other_table_needs_data(make_ctx, data_dbo) -> None:  # type: ignore[no-untyped-def]
    ctx = make_ctx({**FABRIC_ENV, "FABRIC_SMOKE_TABLE": "BOM"})
    with pytest.raises(InfraError, match="only MATERIAL_NDC_XREF"):
        smoke.smoke_load(ctx, lambda *_: FakeLoader())  # type: ignore[arg-type,return-value]


def test_smoke_load_dry_run_labels_the_rest_calls_and_sends_nothing(
    make_ctx, shell, data_dbo, capsys
) -> None:  # type: ignore[no-untyped-def]
    _write_xref(data_dbo, 5)
    idle = ReplayTransport([])
    ctx = over(make_ctx, idle, env=FABRIC_ENV, dry_run=True)
    assert smoke.smoke_load(ctx) == 0
    assert shell.calls == []
    assert idle.received == []
    err = capsys.readouterr().err
    for line in (
        f"+ GET {BASE}/workspaces/{WS}, then GET {BASE}/workspaces/{WS}/"
        f"lakehouses/{LH} # target check",
        f"+ PUT, PATCH append, PATCH flush {DFS}/{LH}/Files/smoke/"
        "MATERIAL_NDC_XREF.parquet",
        f"+ POST {BASE}/workspaces/{WS}/lakehouses/{LH}/schemas/dbo/tables/"
        "MATERIAL_NDC_XREF/load?beta=True",
        f"+ GET {BASE}/workspaces/{WS}/lakehouses/{LH}, then POST {BASE}/workspaces/"
        f"{WS}/sqlEndpoints/<sql-endpoint-id>/refreshMetadata",
    ):
        assert line in err


def test_smoke_default_api_loader_uses_the_context_azure_auth(
    make_ctx, shell, data_dbo
) -> None:  # type: ignore[no-untyped-def]
    transport = ReplayTransport([fabric("workspace_get"), fabric("lakehouse_get")])
    ctx = make_ctx(FABRIC_ENV, azure=AzureAuth(StaticCredential(), transport))
    smoke.default_api_loader(ctx).verify_target("example-ws", "example_lh")
    assert [r.url for r in transport.received] == [
        f"{BASE}/workspaces/{WS}",
        f"{BASE}/workspaces/{WS}/lakehouses/{LH}",
    ]


def test_cli_rejects_the_method_flag(capsys) -> None:  # type: ignore[no-untyped-def]
    parser = cli.build_parser()
    args = parser.parse_args(["fabric", "smoke-load"])
    assert (args.platform, args.command) == ("fabric", "smoke-load")
    assert not hasattr(args, "method")
    with pytest.raises(SystemExit):
        parser.parse_args(["fabric", "smoke-load", "--method", "api"])
    assert "unrecognized arguments: --method api" in capsys.readouterr().err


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
