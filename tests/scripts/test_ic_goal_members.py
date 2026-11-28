"""The ic_goal membership check, with a fake guard, settings, principals and
backend. No test makes a live call."""

import importlib.util
from pathlib import Path

import pytest

from pharma_eval.agent.config import DatabricksEndpoint, HarnessConfig
from pharma_eval.agent.principals import DatabricksCredentials, Principal
from pharma_eval.agent.sql_backends import QueryResult, SqlExecutionError
from pharma_eval.records import Role
from pharma_infra.databricks.warehouse import SHARED_WAREHOUSE_ID

_LIVE = Path(__file__).resolve().parents[2] / "scripts" / "live"
_HOST = "adb-123.azuredatabricks.net"
_BENCH_ID = "581c0f2b3ff0030c"
_BENCH = f"/sql/1.0/warehouses/{_BENCH_ID}"
_SQL = (
    "SELECT is_account_group_member('FIELD_SALES') "
    "OR is_account_group_member('COMP_ANALYST')"
)
_ENV = {"DATABRICKS_HOST": _HOST, "FS_ID": "fs-id-1", "FS_KEY": "fs-secret-1"}
_ENV |= {"CA_ID": "ca-id-2", "CA_KEY": "ca-secret-2"}
_FS, _CA = Role.FIELD_SALES, Role.COMP_ANALYST
_PRINCIPALS = {
    _FS: Principal(_FS, "fs-sp", DatabricksCredentials("FS_ID", "FS_KEY")),
    _CA: Principal(_CA, "ca-sp", DatabricksCredentials("CA_ID", "CA_KEY")),
}
Answers = dict[Role, bool | Exception]
_TRUE: Answers = {_FS: True, _CA: True}


class FakeBackend:
    """Answers each role with a bool, or raises the role's error."""

    def __init__(self, answers: Answers) -> None:
        self.answers = answers
        self.calls: list[tuple[str, Role, str, str | None]] = []
        self.closed = False

    def execute(self, sql: str, p: Principal, rows: int, timeout: int) -> QueryResult:
        self.calls.append((sql, p.role, p.name, p.application_id))
        answer = self.answers[p.role]
        if isinstance(answer, Exception):
            raise answer
        return QueryResult(columns=["member"], rows=[[answer]])

    def close(self) -> None:
        self.closed = True


def _main(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    env: dict[str, str],
    answers: Answers,
    guard_ok: bool = True,
) -> tuple[object, list[str], FakeBackend]:
    """Run main with the fakes. Returns the exit code, the steps and the backend."""
    monkeypatch.syspath_prepend(str(_LIVE))
    spec = importlib.util.spec_from_file_location(
        "ic_goal", _LIVE / "ic_goal_members.py"
    )
    assert spec is not None and spec.loader is not None
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    assert script.OUT_DIR == script.guard.B1_DONE.parent / "ic_goal_members"
    monkeypatch.setattr(script, "OUT_DIR", tmp_path)
    for key in ("DATABRICKS_HTTP_PATH", "DATABRICKS_WAREHOUSE_ID"):
        monkeypatch.delenv(key, raising=False)
    for key, value in (_ENV | env).items():
        monkeypatch.setenv(key, value)
    steps: list[str] = []
    backend = FakeBackend(answers)
    config = script.guard.ROOT / "eval" / "config"

    def step(name: str, path: Path, out: object) -> object:
        assert path == config / f"{name}.yaml", path
        steps.append(name)
        return out

    def guard() -> None:
        if not guard_ok:
            raise SystemExit("live script refused: no marker")

    def sign_in(endpoint: DatabricksEndpoint) -> FakeBackend:
        assert endpoint == DatabricksEndpoint(_HOST, _BENCH)
        steps.append("sign in")
        return backend

    harness = HarnessConfig()
    monkeypatch.setattr(script.guard, "require_ready", guard)
    monkeypatch.setattr(
        script, "load_harness_config", lambda p: step("harness", p, harness)
    )
    monkeypatch.setattr(
        script, "load_principals", lambda p: step("principals", p, _PRINCIPALS)
    )
    monkeypatch.setattr(script, "databricks_backend", sign_in)
    with pytest.raises(SystemExit) as exit_info:
        script.main()
    return exit_info.value.code, steps, backend


def test_guard_refusal_stops_before_any_setting_or_backend(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    code, steps, backend = _main(monkeypatch, tmp_path, {}, _TRUE, guard_ok=False)
    assert (code, steps, backend.calls) == ("live script refused: no marker", [], [])


_ID, _PATH = "DATABRICKS_WAREHOUSE_ID", "DATABRICKS_HTTP_PATH"


@pytest.mark.parametrize(
    ("env", "reaches"),
    [
        ({_ID: _BENCH_ID}, True),
        ({_PATH: _BENCH}, True),
        ({_ID: SHARED_WAREHOUSE_ID}, False),
        ({_PATH: f"/sql/1.0/warehouses/{SHARED_WAREHOUSE_ID}"}, False),
        ({_PATH: "/sql/1.0/warehouses/0123456789abcdef"}, False),
        ({_ID: _BENCH_ID, _PATH: "/sql/protocolv1/o/1/0101-abc"}, False),
    ],
)
def test_only_the_bench_warehouse_reaches_sign_in(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    env: dict[str, str],
    reaches: bool,
) -> None:
    code, steps, backend = _main(monkeypatch, tmp_path, env, _TRUE)
    if reaches:
        assert (code, steps) == (0, ["harness", "principals", "sign in"])
    else:
        refused = f"ic_goal check refused: the endpoint is not {_BENCH_ID}"
        assert (code, steps, backend.calls) == (refused, ["harness"], [])


_ERROR = SqlExecutionError(f"could not connect: {_HOST} said no to fs-id-1")


@pytest.mark.parametrize(
    ("answers", "results", "code"),
    [
        (_TRUE, ["true", "true"], 0),
        ({_FS: True, _CA: False}, ["true", "false"], 1),
        (
            {_FS: _ERROR, _CA: True},
            ["error: could not connect: <hidden> said no to <hidden>", "true"],
            1,
        ),
    ],
)
def test_each_role_runs_the_statement_as_its_principal_and_sets_the_exit_code(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    answers: Answers,
    results: list[str],
    code: int,
) -> None:
    got, _, backend = _main(monkeypatch, tmp_path, {_ID: _BENCH_ID}, answers)
    assert (got, backend.closed) == (code, True)
    assert backend.calls == [
        (_SQL, _FS, "fs-sp", "fs-id-1"),
        (_SQL, _CA, "ca-sp", "ca-id-2"),
    ]
    lines = [f"FIELD_SALES fs-sp {results[0]}", f"COMP_ANALYST ca-sp {results[1]}"]
    out = capsys.readouterr().out
    assert out.splitlines() == lines
    [log] = tmp_path.glob("ic_goal_members_*.log")
    stamps, logged = zip(*(line.split(" ", 1) for line in log.read_text().splitlines()))
    assert list(logged) == lines
    assert all(stamp.endswith("+00:00") for stamp in stamps), stamps
    for value in _ENV.values():
        assert value not in out + log.read_text(), value
