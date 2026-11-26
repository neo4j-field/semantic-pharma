"""Validation CLI behavior against fake Databricks statements."""

from __future__ import annotations

import re
import secrets
from dataclasses import dataclass, field
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from databricks.sdk.service.sql import (
    ServiceError,
    StatementResponse,
    StatementState,
    StatementStatus,
)

from pharma_semantic.databricks import deploy, validate
from pharma_semantic.databricks.cli import _parser, main
from pharma_semantic.databricks.common import (
    LAYER_CATALOG,
    METRICS_SCHEMA,
    TOOLS_SCHEMA,
)

SCRATCH = f"{LAYER_CATALOG}.validate_0a1b2c3d"
WH = "wh-123"
_CREATE_TARGET = re.compile(
    r"\A\s*CREATE\s+(?:OR\s+REPLACE\s+)?(?:FUNCTION|VIEW|TABLE)\s+(\S+?)[\s(]",
    re.IGNORECASE,
)


@dataclass
class FakeStatements:
    """Statement execution that fails each statement containing ``fail_on``."""

    fail_on: tuple[str, ...] = ()
    executed: list[str] = field(default_factory=list)

    def execute_statement(self, **kwargs: Any) -> StatementResponse:
        sql: str = kwargs["statement"]
        self.executed.append(sql)
        assert kwargs["warehouse_id"] == WH
        assert "catalog" not in kwargs and "schema" not in kwargs
        if any(needle in sql for needle in self.fail_on):
            status = StatementStatus(
                state=StatementState.FAILED,
                error=ServiceError(
                    message="[UNSUPPORTED_SUBQUERY_EXPRESSION_CATEGORY]"
                ),
                sql_state="0A000",
            )
        else:
            status = StatementStatus(state=StatementState.SUCCEEDED)
        return StatementResponse(statement_id=f"st{len(self.executed)}", status=status)


@pytest.fixture
def workspace(monkeypatch: pytest.MonkeyPatch) -> SimpleNamespace:
    ws = SimpleNamespace(
        statement_execution=FakeStatements(),
        config=SimpleNamespace(host="https://fake.databricks"),
        profiles=[],
    )

    def factory(profile: str | None) -> SimpleNamespace:
        ws.profiles.append(profile)
        return ws

    monkeypatch.setattr(deploy, "workspace_client", factory)
    monkeypatch.setattr(secrets, "token_hex", lambda _: "0a1b2c3d")
    return ws


def test_cli_reports_every_failure_and_exits_non_zero(
    compiled: Path,
    workspace: SimpleNamespace,
    capsys: pytest.CaptureFixture[str],
) -> None:
    workspace.statement_execution.fail_on = (
        "pharma_semantic.validate_0a1b2c3d.check_policy(",
        "pharma_semantic.validate_0a1b2c3d.paid_rate\n",
    )
    plan = str(compiled / "deploy_plan.json")
    argv = ["validate", "--plan", plan, "--var", f"WAREHOUSE_ID={WH}"]
    code = main([*argv, "--profile", "dev"])
    assert code == 1
    out = capsys.readouterr().out
    failed = [line for line in out.splitlines() if line.startswith("FAILED")]
    assert len(failed) == 2
    assert re.match(
        rf"FAILED step \d+ \[functions\] function {TOOLS_SCHEMA}\.check_policy: "
        r"statement FAILED: \[UNSUPPORTED_SUBQUERY_EXPRESSION_CATEGORY\] "
        r"\(SQLSTATE 0A000\)",
        failed[0],
    )
    assert re.match(
        rf"FAILED step \d+ \[metric_views\] metric view {METRICS_SCHEMA}\.paid_rate: ",
        failed[1],
    )
    assert f"schema={SCRATCH}" in out
    assert "validate: 2 of " in out
    executed = workspace.statement_execution.executed
    assert executed[0].startswith(f"CREATE SCHEMA {SCRATCH} ")
    assert executed[-1] == validate.drop_schema_sql(SCRATCH)
    assert workspace.profiles == ["dev"]
    for sql in executed[1:-1]:
        created = _CREATE_TARGET.match(sql)
        assert created is not None
        assert created.group(1).startswith(f"{SCRATCH}.")


def test_cli_exits_zero_when_everything_is_accepted(
    compiled: Path,
    workspace: SimpleNamespace,
    capsys: pytest.CaptureFixture[str],
) -> None:
    plan = str(compiled / "deploy_plan.json")
    assert main(["validate", "--plan", plan, "--var", f"WAREHOUSE_ID={WH}"]) == 0
    assert "validate: all " in capsys.readouterr().out


def test_cli_needs_a_warehouse_before_any_call(
    compiled: Path,
    workspace: SimpleNamespace,
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert main(["validate", "--plan", str(compiled / "deploy_plan.json")]) == 2
    assert "--var WAREHOUSE_ID=" in capsys.readouterr().err
    assert workspace.profiles == []
    assert workspace.statement_execution.executed == []


def test_cli_dry_run_prints_the_statements_without_calls(
    compiled: Path,
    workspace: SimpleNamespace,
    capsys: pytest.CaptureFixture[str],
) -> None:
    code = main(["validate", "--dry-run", "--plan", str(compiled / "deploy_plan.json")])
    assert code == 0
    captured = capsys.readouterr()
    assert workspace.profiles == []
    assert workspace.statement_execution.executed == []
    assert captured.out.startswith(f"-- [validate]\nCREATE SCHEMA {SCRATCH} ")
    assert f"CREATE OR REPLACE FUNCTION {SCRATCH}.check_policy(" in captured.out
    assert f"CREATE OR REPLACE VIEW {SCRATCH}.paid_rate\n" in captured.out
    assert f"FUNCTION {TOOLS_SCHEMA}." not in captured.out
    assert f"VIEW {METRICS_SCHEMA}." not in captured.out
    assert captured.out.rstrip().endswith(f"DROP SCHEMA IF EXISTS {SCRATCH} CASCADE;")
    assert f"statements in {SCRATCH}" in captured.err


def test_cli_parses_the_deploy_options(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    # The --plan default prefers data/semantic/databricks when it holds a plan,
    # so check the committed default from a folder with no data/.
    monkeypatch.chdir(tmp_path)
    args = _parser().parse_args(
        ["validate", "--governance", "direct", "--var", "A=1", "--profile", "p"]
    )
    assert args.plan == Path("semantic/databricks/deploy_plan.json")
    assert (args.governance, args.var, args.profile) == ("direct", ["A=1"], "p")
    assert not args.dry_run
