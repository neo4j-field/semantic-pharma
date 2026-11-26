"""Behavior of scripts/eval_sqlglot_guard.py, the sqlglot SQL guard evaluation."""

import importlib.util
import io
import sys
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest

from pharma_eval.agent import sql_guard
from pharma_eval.agent.sql_guard import SemanticFence
from pharma_eval.scoring.audit_models import AuditCall, AuditStatement
from pharma_eval.scoring.auditor import Auditor

_SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "eval_sqlglot_guard.py"


def _load_script() -> ModuleType:
    spec = importlib.util.spec_from_file_location("eval_sqlglot_guard", _SCRIPT)
    if spec is None or spec.loader is None:
        raise ImportError(_SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


esg = _load_script()

FENCE = SemanticFence(
    arms=frozenset({"W", "N"}),
    names=frozenset({"pharma_semantic"}),
    schemas=frozenset({"information_schema"}),
    statements=frozenset({"SHOW", "DESCRIBE", "DESC"}),
    catalogs=frozenset({"system"}),
    functions=frozenset({"IDENTIFIER", "TABLE_CHANGES"}),
)


@pytest.mark.parametrize("dialect", ["databricks", "tsql"])
@pytest.mark.parametrize(
    "sql",
    [
        "SELECT 1",
        "WITH t AS (SELECT 1 AS n) SELECT n FROM t;",
        "SELECT 1 UNION SELECT 2",
    ],
)
def test_sqlglot_accepts_one_query(dialect: str, sql: str) -> None:
    assert esg.sqlglot_read_only(sql, dialect) == esg.ACCEPT


@pytest.mark.parametrize(
    ("sql", "reason"),
    [
        ("", "empty or non-SQL statement"),
        ("SELECT 1; SELECT 2", "expected exactly one statement"),
        ("DROP TABLE a", "not a query: Drop"),
        ("SELECT * INTO new_t FROM a", "not read-only: Into"),
        ("WITH t AS (SELECT 1) UPDATE a SET x = 1", "not a query: Update"),
        ("SHOW TABLES", "not a query: Command"),
        ("SELECT 1 KILL 52", "sqlglot cannot parse it: ParseError"),
    ],
)
def test_sqlglot_rejects_with_a_reason(sql: str, reason: str) -> None:
    assert esg.sqlglot_read_only(sql, "databricks") == esg.Verdict(False, reason)


def test_a_dollar_quote_bypass_counts_as_a_miss() -> None:
    # Spark reads $$ ' $$ as a string, so the DROP is a second, live statement.
    # sqlglot's Databricks tokenizer reads the quote as opening a string instead.
    sql = "SELECT $$ ' $$, 1; DROP TABLE t -- '"
    case = esg.GuardCase(sql, esg.Verdict(False, "dollar-quoted"))
    approaches = esg.guard_approaches()
    assert approaches["sqlglot databricks"](sql) is True
    assert approaches["unreadable() + sqlglot both"](sql) is False
    assert esg.misses([case], approaches["sqlglot databricks"]) == [case]
    assert esg.misses([case], approaches["unreadable() + sqlglot both"]) == []


@pytest.mark.parametrize(
    ("sql", "refused"),
    [
        ("SELECT * FROM IDENTIFIER('pharma_' || 'semantic.metrics.x')", True),
        ("SELECT * FROM system.access.audit", True),
        ("SELECT * FROM pharma_demo.information_schema.tables", True),
        ("SELECT information_schema.tables.table_name FROM x", True),
        ("SELECT t.table_name FROM x AS t", False),
        ("SELECT * FROM core.rxt_wkly -- not pharma_semantic", True),
        ("SHOW SCHEMAS", True),
        ("SELECT * FROM core.rxt_wkly", False),
        ("SELECT * FROM pharma_demo.system.x", False),
    ],
)
def test_the_sqlglot_fence(sql: str, refused: bool) -> None:
    assert esg.sqlglot_fence_refuses(sql, FENCE, "databricks") is refused


def test_the_recorder_keeps_each_verdict_and_restores_the_guard(tmp_path: Path) -> None:
    test_file = tmp_path / "test_cases.py"
    test_file.write_text(
        "import pytest\n"
        "from pharma_eval.agent.sql_guard import (\n"
        "    ReadOnlyViolationError, SemanticFence, check_read_only)\n"
        "FENCE = SemanticFence(frozenset(), frozenset({'x'}), frozenset(),"
        " frozenset())\n"
        "def test_cases():\n"
        "    check_read_only('SELECT 1')\n"
        "    with pytest.raises(ReadOnlyViolationError):\n"
        "        check_read_only('DROP TABLE a')\n"
        "    assert FENCE.reasons('SELECT x', platform=None) == ['referenced x']\n"
    )
    original = sql_guard.check_read_only
    guard, fence = esg.record_cases(["-p", "no:cacheprovider", str(test_file)])
    assert sql_guard.check_read_only is original
    assert [(c.sql, c.current.accepted) for c in guard] == [
        ("SELECT 1", True),
        ("DROP TABLE a", False),
    ]
    assert "DROP" in guard[1].current.reason
    assert [(c.sql, c.refused) for c in fence] == [("SELECT x", True)]


def test_a_failing_test_run_raises(tmp_path: Path) -> None:
    test_file = tmp_path / "test_fails.py"
    test_file.write_text("def test_fails():\n    assert False\n")
    with pytest.raises(RuntimeError, match="exit code"):
        esg.record_cases(["-p", "no:cacheprovider", str(test_file)])


def test_the_report_lists_each_miss() -> None:
    guard = [
        esg.GuardCase("SELECT 1", esg.ACCEPT),
        esg.GuardCase("SELECT $$ ' $$, 1; DROP TABLE t -- '", esg.Verdict(False, "x")),
    ]
    out = io.StringIO()
    esg.write_report(guard, [], out)
    report = out.getvalue()
    assert "| sqlglot databricks | 1/1 | 0/1 | 1 |" in report
    assert "| unreadable() + sqlglot both | 1/1 | 1/1 | 0 |" in report
    assert "\"SELECT $$ ' $$, 1; DROP TABLE t -- '\"" in report


def test_the_recorder_skips_the_table_names_the_auditor_checks() -> None:
    def fairness_reasons(sql: str, *, platform: str | None) -> list[str]:
        # Looked up at call time, so it reaches the recording SemanticFence.reasons.
        return FENCE.reasons(sql, platform=platform)

    auditor = SimpleNamespace(
        policy=SimpleNamespace(fence=FENCE), fairness_reasons=fairness_reasons
    )
    call = AuditCall(
        index=0,
        tool="run_sql",
        source="tool",
        statements=[AuditStatement(sql="SELECT * FROM pharma_semantic.m")],
        tables=["raw_3p.pathpt_lvl"],
    )
    original = Auditor._flags
    with esg._recording() as (_, fence):
        flags = Auditor._flags(auditor, call, "W")  # type: ignore[arg-type]
    assert Auditor._flags is original
    assert [flag.what for flag in flags] == ["arm W referenced pharma_semantic"]
    assert [(c.sql, c.refused) for c in fence.values()] == [
        ("SELECT * FROM pharma_semantic.m", True)
    ]


def test_named_test_paths_keep_the_fixed_pytest_args(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[list[str]] = []

    def fake_main(args: list[str]) -> pytest.ExitCode:
        seen.append(args)
        return pytest.ExitCode.OK

    monkeypatch.setattr(esg.pytest, "main", fake_main)
    assert esg.main(["--out", str(tmp_path / "r.md"), "tests/pharma_eval"]) == 0
    assert seen == [["-q", *esg.FIXED_PYTEST_ARGS, "tests/pharma_eval"]]
    assert "not docker" in esg.FIXED_PYTEST_ARGS
    assert f"--ignore={esg.OWN_TESTS}" in esg.FIXED_PYTEST_ARGS
