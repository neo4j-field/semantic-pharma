"""Behavior of the ic_goal membership check, with a fake guard, settings,
principals and backend. No test makes a live call."""

import importlib.util
from pathlib import Path
from types import ModuleType

import pytest

from pharma_eval.agent.config import (
    WAREHOUSE_HTTP_PATH,
    DatabricksCredentials,
    DatabricksEndpoint,
    HarnessConfig,
    Principal,
)
from pharma_eval.agent.sql_backends import QueryResult, SqlExecutionError
from pharma_eval.records import Role
from pharma_infra.databricks.warehouse import SHARED_WAREHOUSE_ID

_LIVE = Path(__file__).resolve().parents[2] / "scripts" / "live"
_HOST = "adb-123.azuredatabricks.net"
_BENCH = "/sql/1.0/warehouses/581c0f2b3ff0030c"
_STATEMENT = (
    "SELECT is_account_group_member('FIELD_SALES') "
    "OR is_account_group_member('COMP_ANALYST')"
)
_ENV = {
    "DATABRICKS_HOST": _HOST,
    "FS_CLIENT_ID": "fs-client-id-1",
    "FS_SECRET": "fs-secret-1",
    "CA_CLIENT_ID": "ca-client-id-2",
    "CA_SECRET": "ca-secret-2",
}
_PRINCIPALS = {
    Role.FIELD_SALES: Principal(
        Role.FIELD_SALES, "fs-sp", DatabricksCredentials("FS_CLIENT_ID", "FS_SECRET")
    ),
    Role.COMP_ANALYST: Principal(
        Role.COMP_ANALYST, "ca-sp", DatabricksCredentials("CA_CLIENT_ID", "CA_SECRET")
    ),
}


@pytest.fixture
def script(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> ModuleType:
    monkeypatch.syspath_prepend(str(_LIVE))
    spec = importlib.util.spec_from_file_location(
        "ic_goal_members", _LIVE / "ic_goal_members.py"
    )
    if spec is None or spec.loader is None:
        raise ImportError("ic_goal_members")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.OUT_DIR == module.guard.B1_DONE.parent / "ic_goal_members"
    monkeypatch.setattr(module, "OUT_DIR", tmp_path / "ic_goal_members")
    for key in ("DATABRICKS_HTTP_PATH", "DATABRICKS_WAREHOUSE_ID"):
        monkeypatch.delenv(key, raising=False)
    for key, value in _ENV.items():
        monkeypatch.setenv(key, value)
    return module


class FakeBackend:
    """Answers each role from ``answers``: a bool, or an error to raise."""

    def __init__(self, answers: dict[Role, bool | Exception]) -> None:
        self.answers = answers
        self.calls: list[tuple[str, Role, str, str | None]] = []
        self.closed = False

    def execute(
        self, sql: str, principal: Principal, max_rows: int, timeout_s: int
    ) -> QueryResult:
        self.calls.append(
            (sql, principal.role, principal.name, principal.application_id)
        )
        answer = self.answers[principal.role]
        if isinstance(answer, Exception):
            raise answer
        return QueryResult(columns=["member"], rows=[[answer]])

    def close(self) -> None:
        self.closed = True


def _patch(
    monkeypatch: pytest.MonkeyPatch,
    script: ModuleType,
    backend: FakeBackend,
    calls: list[str],
) -> None:
    def harness(path: Path) -> HarnessConfig:
        assert path == script.guard.ROOT / "eval" / "config" / "harness.yaml"
        calls.append("settings")
        return HarnessConfig()

    def principals(path: Path) -> dict[Role, Principal]:
        assert path == script.guard.ROOT / "eval" / "config" / "principals.yaml"
        calls.append("principals")
        return dict(_PRINCIPALS)

    def build(endpoint: DatabricksEndpoint) -> FakeBackend:
        assert endpoint == DatabricksEndpoint(_HOST, _BENCH)
        calls.append("sign in")
        return backend

    monkeypatch.setattr(script.guard, "require_ready", lambda: calls.append("guard"))
    monkeypatch.setattr(script, "load_harness_config", harness)
    monkeypatch.setattr(script, "load_principals", principals)
    monkeypatch.setattr(script, "databricks_backend", build)


def test_guard_refusal_stops_before_any_setting_or_backend(
    monkeypatch: pytest.MonkeyPatch, script: ModuleType
) -> None:
    calls: list[str] = []
    _patch(monkeypatch, script, FakeBackend({}), calls)

    def refuse() -> None:
        calls.append("guard")
        raise SystemExit("live script refused: the B1 done marker does not exist")

    monkeypatch.setattr(script.guard, "require_ready", refuse)
    with pytest.raises(SystemExit) as exit_info:
        script.main()
    assert exit_info.value.code == (
        "live script refused: the B1 done marker does not exist"
    )
    assert calls == ["guard"]


@pytest.mark.parametrize(
    ("env", "reaches"),
    [
        ({"DATABRICKS_WAREHOUSE_ID": "581c0f2b3ff0030c"}, True),
        ({"DATABRICKS_HTTP_PATH": _BENCH}, True),
        ({"DATABRICKS_WAREHOUSE_ID": SHARED_WAREHOUSE_ID}, False),
        (
            {"DATABRICKS_HTTP_PATH": WAREHOUSE_HTTP_PATH.format(SHARED_WAREHOUSE_ID)},
            False,
        ),
        ({"DATABRICKS_HTTP_PATH": "/sql/1.0/warehouses/0123456789abcdef"}, False),
        (
            {
                "DATABRICKS_WAREHOUSE_ID": "581c0f2b3ff0030c",
                "DATABRICKS_HTTP_PATH": "/sql/protocolv1/o/1/0101-abc",
            },
            False,
        ),
    ],
)
def test_only_the_bench_warehouse_reaches_sign_in(
    monkeypatch: pytest.MonkeyPatch,
    script: ModuleType,
    capsys: pytest.CaptureFixture[str],
    env: dict[str, str],
    reaches: bool,
) -> None:
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    calls: list[str] = []
    backend = FakeBackend({Role.FIELD_SALES: True, Role.COMP_ANALYST: True})
    _patch(monkeypatch, script, backend, calls)
    with pytest.raises(SystemExit) as exit_info:
        script.main()
    if reaches:
        assert exit_info.value.code == 0
        assert calls == ["guard", "settings", "principals", "sign in"]
        return
    message = str(exit_info.value.code)
    assert message.startswith("ic_goal check refused:"), message
    assert calls == ["guard", "settings"]
    assert backend.calls == []
    for value in env.values():
        assert value not in message + capsys.readouterr().out


_ERROR = SqlExecutionError(
    f"could not connect as fs-sp: request to {_HOST} for fs-client-id-1 failed"
)


@pytest.mark.parametrize(
    ("answers", "lines", "code"),
    [
        (
            {Role.FIELD_SALES: True, Role.COMP_ANALYST: True},
            ["FIELD_SALES fs-sp true", "COMP_ANALYST ca-sp true"],
            0,
        ),
        (
            {Role.FIELD_SALES: True, Role.COMP_ANALYST: False},
            ["FIELD_SALES fs-sp true", "COMP_ANALYST ca-sp false"],
            1,
        ),
        (
            {Role.FIELD_SALES: _ERROR, Role.COMP_ANALYST: True},
            [
                "FIELD_SALES fs-sp error: could not connect as fs-sp: request to"
                " <hidden> for <hidden> failed",
                "COMP_ANALYST ca-sp true",
            ],
            1,
        ),
    ],
)
def test_each_role_runs_the_statement_as_its_principal_and_sets_the_exit_code(
    monkeypatch: pytest.MonkeyPatch,
    script: ModuleType,
    capsys: pytest.CaptureFixture[str],
    answers: dict[Role, bool | Exception],
    lines: list[str],
    code: int,
) -> None:
    monkeypatch.setenv("DATABRICKS_WAREHOUSE_ID", "581c0f2b3ff0030c")
    backend = FakeBackend(answers)
    _patch(monkeypatch, script, backend, [])
    with pytest.raises(SystemExit) as exit_info:
        script.main()
    assert exit_info.value.code == code
    assert backend.calls == [
        (_STATEMENT, Role.FIELD_SALES, "fs-sp", "fs-client-id-1"),
        (_STATEMENT, Role.COMP_ANALYST, "ca-sp", "ca-client-id-2"),
    ]
    assert backend.closed
    out = capsys.readouterr().out
    assert out.splitlines() == lines
    [log] = list(script.OUT_DIR.glob("*.log"))
    logged = log.read_text().splitlines()
    assert [line.split(" ", 1)[1] for line in logged] == lines
    assert all(line.split(" ", 1)[0].endswith("+00:00") for line in logged), logged
    for value in _ENV.values():
        assert value not in out + log.read_text(), value
