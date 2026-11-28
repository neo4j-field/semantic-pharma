"""Behavior of the federation check, with a fake SQL runner and a fake Genie client."""

import importlib.util
import json
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest

from pharma_eval.agent.genie import GenieMessageState, GenieQuery, GenieRows
from pharma_infra.core.context import Context

_LIVE = Path(__file__).resolve().parents[2] / "scripts" / "live"
_ENV = {"DATABRICKS_WAREHOUSE_ID": "wh-bench", "PHARMA_GENIE_SPACE_ID": "space-1"}


@pytest.fixture
def script(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> ModuleType:
    monkeypatch.syspath_prepend(str(_LIVE))
    spec = importlib.util.spec_from_file_location(
        "federation_check", _LIVE / "federation_check.py"
    )
    if spec is None or spec.loader is None:
        raise ImportError("federation_check")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert not module.OUT_DIR.is_relative_to(module.guard.ROOT)
    monkeypatch.setattr(module, "OUT_DIR", tmp_path / "federation")
    return module


class FakeWarehouse:
    """Fails the plain walk, lacks the days_of_supply view, returns billing rows."""

    def __init__(self, script: ModuleType, billing: list[list[str | None]]) -> None:
        self.script = script
        self.billing = billing

    def run(self, sql: str, params: dict[str, str]) -> object:
        if sql == self.script.WALK_SQL:
            raise self.script.CheckError("walk failed")
        if sql == self.script.BILLING_SQL:
            if not self.billing:
                raise self.script.CheckError("billing denied")
            return self.script.Ran(len(self.billing), self.billing, None)
        return self.script.Ran(2, [], 40)

    def exists(self, full_name: str) -> bool:
        return not full_name.endswith(".days_of_supply")


class FakeGenie:
    def start_conversation(self, space_id: str, content: str) -> GenieMessageState:
        query = GenieQuery("att-1", "SELECT 1")
        return GenieMessageState("c-1", "m-1", "COMPLETED", queries=[query])

    def get_message(self, space_id: str, conversation_id: str, message_id: str) -> None:
        raise AssertionError("a completed message is not polled")

    def get_query_result(
        self, space_id: str, conversation_id: str, message_id: str, attachment_id: str
    ) -> GenieRows:
        return GenieRows(columns=["n"], rows=[["1"], ["2"], ["3"]])


def _run(script: ModuleType, billing: list[list[str | None]]) -> dict[str, object]:
    path = script.run(FakeWarehouse(script, billing), FakeGenie(), "wh-bench", "s")
    data: dict[str, object] = json.loads(path.read_text())
    return data


_VIEW = "SELECT MEASURE(`late_ship_rate`) FROM pharma_semantic.metrics.late_ship_rate"


@pytest.mark.parametrize(
    ("name", "status", "error", "row_count", "runs", "built"),
    [
        (
            "certified shortest_bom_path",
            "ok",
            None,
            2,
            3,
            ({"material_id": "RM-221", "finished_good": "FG-1001"}, "WITH RECURSIVE"),
        ),
        (
            "certified trace_supply_exposure",
            "ok",
            None,
            2,
            3,
            ({"supplier_id": "S-104", "material_id": "RM-221"}, "w.depth < 10"),
        ),
        (
            "plain recursive walk",
            "failed",
            "walk failed",
            None,
            3,
            ({"material_id": "RM-221"}, "JOIN supply_demo.dbo.bom"),
        ),
        ("metric view days_of_supply", "missing", None, None, 0, None),
        ("metric view late_ship_rate", "ok", None, 2, 3, ({}, _VIEW)),
        ("metric view qualified_supplier_count", "ok", None, 2, 3, None),
        ("genie supply question", "ok", None, 3, 1, None),
    ],
)
def test_every_check_runs_and_records_each_timed_run(
    script: ModuleType,
    name: str,
    status: str,
    error: str | None,
    row_count: int | None,
    runs: int,
    built: tuple[dict[str, str], str] | None,
) -> None:
    checks = {c["name"]: c for c in _run(script, [])["checks"]}  # type: ignore[attr-defined]
    assert list(checks) == [
        "certified shortest_bom_path",
        "certified trace_supply_exposure",
        "plain recursive walk",
        "metric view days_of_supply",
        "metric view late_ship_rate",
        "metric view qualified_supplier_count",
        "genie supply question",
    ]
    check = checks[name]
    assert (check["status"], check["error"], check["row_count"]) == (
        status,
        error,
        row_count,
    )
    assert len(check["runs"]) == runs
    for run in check["runs"]:
        assert run["wall_s"] >= 0
        assert run["error"] == error
        assert run["warehouse_ms"] == (40 if status == "ok" and runs == 3 else None)
    if built is not None:
        check_sql = {c.name: c for c in script.check_list()}[name]
        assert check_sql.params == built[0]
        assert built[1] in check_sql.sql
        assert "MAX RECURSION LEVEL" not in check_sql.sql.upper()


@pytest.mark.parametrize(
    ("billing", "visible", "error"),
    [
        ([], False, "billing denied"),
        ([["SQL", "PREMIUM_SERVERLESS_SQL", "DBU", "0.4"]], False, None),
        ([["GENIE", "PREMIUM_GENIE", "DBU", "0.1"]], True, None),
    ],
)
def test_genie_spend_is_recorded_and_a_failed_read_is_not_visible(
    script: ModuleType,
    billing: list[list[str | None]],
    visible: bool,
    error: str | None,
) -> None:
    spend = _run(script, billing)["genie_spend"]
    assert spend == {
        "in_genie_response": False,
        "visible": visible,
        "error": error,
        "rows": billing,
    }


def test_main_exits_zero_with_a_failed_check_and_prints_the_results_path_last(
    monkeypatch: pytest.MonkeyPatch,
    script: ModuleType,
    capsys: pytest.CaptureFixture[str],
) -> None:
    workspace = SimpleNamespace(current_user=SimpleNamespace(me=lambda: None))
    ctx = Context(env=dict(_ENV), make_workspace=lambda env: workspace)
    monkeypatch.setattr(script.guard, "require_ready", lambda: None)
    monkeypatch.setattr(script.Context, "create", lambda **kw: ctx)
    monkeypatch.setattr(script, "SdkWarehouse", lambda c, w: FakeWarehouse(script, []))
    monkeypatch.setattr(script, "SdkGenieClient", lambda ws: FakeGenie())
    script.main()
    last = Path(capsys.readouterr().out.splitlines()[-1])
    assert last.parent == script.OUT_DIR
    data = json.loads(last.read_text())
    assert (data["warehouse_id"], data["genie_space_id"]) == ("wh-bench", "space-1")
    logs = list(script.OUT_DIR.glob("*.log"))
    assert len(logs) == 1
    assert "plain recursive walk run 3: failed: walk failed" in logs[0].read_text()


def test_refuses_the_shared_warehouse_before_signing_in(
    monkeypatch: pytest.MonkeyPatch, script: ModuleType
) -> None:
    calls: list[str] = []

    def sign_in(env: object) -> object:
        calls.append("sign in")
        raise AssertionError("signed in")

    def create(**kw: object) -> Context:
        calls.append("settings")
        env = {**_ENV, "DATABRICKS_WAREHOUSE_ID": "1ad956697a680c71"}
        return Context(env=env, make_workspace=sign_in)

    monkeypatch.setattr(script.guard, "require_ready", lambda: calls.append("guard"))
    monkeypatch.setattr(script.Context, "create", create)
    with pytest.raises(SystemExit, match="1ad956697a680c71 is the shared warehouse"):
        script.main()
    assert calls == ["guard", "settings"]
