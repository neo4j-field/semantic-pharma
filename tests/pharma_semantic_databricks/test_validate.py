"""``pharma-dbx validate`` against a fake executor. No test uses the network."""

from __future__ import annotations

import re
import sys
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
    REF_SCHEMA,
    TOOLS_SCHEMA,
)

SCRATCH = f"{LAYER_CATALOG}.validate_0a1b2c3d"
WH = "wh-123"
REAL_SCHEMAS = (TOOLS_SCHEMA, METRICS_SCHEMA, REF_SCHEMA, f"{LAYER_CATALOG}.memory")
_CREATE_TARGET = re.compile(
    r"\A\s*CREATE\s+(?:OR\s+REPLACE\s+)?(?:FUNCTION|VIEW|TABLE)\s+(\S+?)[\s(]",
    re.IGNORECASE,
)


@dataclass
class FakeExecutor:
    """A ``DeployClient`` that records each statement. A statement that
    contains one of ``fail_on`` fails. A statement that contains
    ``interrupt_on`` raises ``KeyboardInterrupt``, as Ctrl-C would."""

    fail_on: tuple[str, ...] = ()
    interrupt_on: str | None = None
    executed: list[tuple[str, str]] = field(default_factory=list)

    def execute_sql(self, section: str, sql: str) -> None:
        self.executed.append((section, sql))
        if self.interrupt_on is not None and self.interrupt_on in sql:
            raise KeyboardInterrupt
        for needle in self.fail_on:
            if needle in sql:
                raise deploy.DeployError(f"statement FAILED: rejected {needle}")

    def call_api(self, *args: Any) -> None:
        raise AssertionError("validate makes no API calls")

    @property
    def statements(self) -> list[str]:
        return [sql for _, sql in self.executed]


def _target(name: str, sql: str, index: int = 0) -> validate.Target:
    moved = validate.retarget(sql, SCRATCH)
    assert moved is not None
    kind, original, rewritten = moved
    assert original == name
    return validate.Target(index, "functions", kind, original, rewritten)


FN_A = _target(
    f"{TOOLS_SCHEMA}.fn_a",
    f"CREATE OR REPLACE FUNCTION {TOOLS_SCHEMA}.fn_a(x STRING)\n"
    "RETURNS TABLE (y STRING)\nRETURN SELECT fn_a.x AS y",
    index=3,
)
FN_B = _target(
    f"{TOOLS_SCHEMA}.fn_b",
    f"CREATE OR REPLACE FUNCTION {TOOLS_SCHEMA}.fn_b()\n"
    "RETURNS TABLE (y INT)\nRETURN SELECT 1 AS y",
    index=4,
)
MV_C = _target(
    f"{METRICS_SCHEMA}.mv_c",
    f"CREATE OR REPLACE VIEW {METRICS_SCHEMA}.mv_c\nWITH METRICS\n"
    "LANGUAGE YAML\nAS $$\nversion: 1.1\nsource: pharma_demo.core.t\n$$",
    index=5,
)


def _plan(*steps: dict[str, Any]) -> dict[str, Any]:
    return {"steps": list(steps)}


def _sql_step(section: str, sql: str, **extra: Any) -> dict[str, Any]:
    return {"kind": "sql", "section": section, "phase": "build", "sql": sql} | extra


# Scratch schema name


def test_scratch_schema_is_a_fresh_name_in_the_layer_catalog() -> None:
    first = validate.scratch_schema(LAYER_CATALOG)
    second = validate.scratch_schema(LAYER_CATALOG)
    assert re.fullmatch(rf"{LAYER_CATALOG}\.validate_[0-9a-f]{{8}}", first)
    assert first != second
    assert validate.scratch_schema("cat", "beef") == "cat.validate_beef"


def test_plan_catalog_is_the_catalog_deploy_needs(plan: dict[str, Any]) -> None:
    assert validate.plan_catalog(plan) == LAYER_CATALOG
    assert validate.plan_catalog({"steps": []}) == LAYER_CATALOG


# The rewrite


def test_rewrite_moves_only_the_target_name() -> None:
    sql = (
        f"CREATE OR REPLACE FUNCTION {TOOLS_SCHEMA}.check_policy(\n"
        "  role STRING\n)\nRETURNS TABLE (ok BOOLEAN)\n"
        f"COMMENT 'Wraps {TOOLS_SCHEMA}.check_policy for the agent.'\n"
        f"RETURN SELECT check_policy.role = 'x' AS ok "
        f"FROM {REF_SCHEMA}.roles WHERE role <> '{TOOLS_SCHEMA}.check_policy'"
    )
    moved = validate.retarget(sql, SCRATCH)
    assert moved is not None
    kind, name, rewritten = moved
    assert (kind, name) == ("function", f"{TOOLS_SCHEMA}.check_policy")
    header = f"CREATE OR REPLACE FUNCTION {SCRATCH}.check_policy(\n"
    assert rewritten.startswith(header)
    # The name in the comment, the input reference and the string stay put.
    assert rewritten[len(header) :] == sql[sql.index("(\n") + 2 :]
    assert rewritten.count(f"{TOOLS_SCHEMA}.check_policy") == 2
    assert "check_policy.role" in rewritten
    assert f"FROM {REF_SCHEMA}.roles" in rewritten


def test_rewrite_moves_a_metric_view() -> None:
    sql = (
        f"CREATE OR REPLACE VIEW {METRICS_SCHEMA}.paid_rate\nWITH METRICS\n"
        "LANGUAGE YAML\nAS $$\ncomment: see pharma_semantic.metrics.paid_rate\n$$"
    )
    moved = validate.retarget(sql, SCRATCH)
    assert moved == (
        "metric view",
        f"{METRICS_SCHEMA}.paid_rate",
        sql.replace(f"{METRICS_SCHEMA}.paid_rate\n", f"{SCRATCH}.paid_rate\n", 1),
    )


@pytest.mark.parametrize(
    ("sql", "expected"),
    [
        (
            "  create function  pharma_semantic . tools . f()\nRETURN 1",
            f"  create function  {SCRATCH}.f()\nRETURN 1",
        ),
        (
            "CREATE FUNCTION IF NOT EXISTS `pharma_semantic`.`tools`.`my fn`()"
            " RETURN 1",
            f"CREATE FUNCTION IF NOT EXISTS {SCRATCH}.`my fn`() RETURN 1",
        ),
        (
            "CREATE OR REPLACE VIEW `a.b`.s.v WITH METRICS LANGUAGE YAML AS $$x$$",
            f"CREATE OR REPLACE VIEW {SCRATCH}.v WITH METRICS LANGUAGE YAML AS $$x$$",
        ),
    ],
)
def test_rewrite_reads_spacing_case_and_backticks(sql: str, expected: str) -> None:
    moved = validate.retarget(sql, SCRATCH)
    assert moved is not None
    assert moved[2] == expected


@pytest.mark.parametrize(
    "sql",
    [
        "CREATE SCHEMA IF NOT EXISTS pharma_semantic.tools",
        "CREATE OR REPLACE TABLE pharma_semantic.ref.roles (role STRING)",
        "CREATE OR REPLACE VIEW pharma_semantic.ref.v AS SELECT 1",
        "ALTER TABLE pharma_demo.core.t SET ROW FILTER pharma_semantic.tools.f ON ()",
        "COMMENT ON FUNCTION pharma_semantic.tools.f IS 'CREATE FUNCTION x.y.z'",
        "SET TAG ON VIEW pharma_semantic.metrics.paid_rate `t` = `v`",
    ],
)
def test_rewrite_skips_other_statements(sql: str) -> None:
    assert validate.retarget(sql, SCRATCH) is None


@pytest.mark.parametrize(
    "sql",
    [
        "CREATE FUNCTION tools.f() RETURN 1",
        "CREATE FUNCTION f() RETURN 1",
        "CREATE VIEW c.s.t.v WITH METRICS LANGUAGE YAML AS $$x$$",
    ],
)
def test_rewrite_refuses_a_name_that_is_not_three_part(sql: str) -> None:
    with pytest.raises(validate.ValidateError, match=r"catalog\.schema\.name"):
        validate.retarget(sql, SCRATCH)


# The plan's targets


def test_targets_are_every_function_and_metric_view(plan: dict[str, Any]) -> None:
    found = validate.targets(plan, SCRATCH)
    expected = [
        index
        for index, step in deploy.select_steps(plan)
        if step["kind"] == "sql"
        and re.match(r"\s*CREATE OR REPLACE (FUNCTION|VIEW) ", step["sql"])
    ]
    assert [t.index for t in found] == expected
    assert {t.section for t in found} == {"governance", "functions", "metric_views"}
    assert {t.kind for t in found} == {"function", "metric view"}
    assert any(t.name == f"{TOOLS_SCHEMA}.check_policy" for t in found)
    for target in found:
        original = plan["steps"][target.index]["sql"]
        # Only the target moved, and the scratch name is the only new text.
        assert target.sql.count(SCRATCH) == 1
        assert (
            target.sql.replace(f"{SCRATCH}.", f"{target.name.rsplit('.', 1)[0]}.", 1)
            == original
        )


def test_targets_create_nothing_in_the_real_schemas(plan: dict[str, Any]) -> None:
    for target in validate.targets(plan, SCRATCH):
        created = _CREATE_TARGET.match(target.sql)
        assert created is not None
        assert created.group(1) == f"{SCRATCH}.{target.short}"
        assert not created.group(1).startswith(REAL_SCHEMAS)


def test_targets_fill_variables_and_follow_the_governance_variant() -> None:
    plan = _plan(
        _sql_step("schemas", "CREATE SCHEMA IF NOT EXISTS c.s"),
        _sql_step(
            "governance",
            "CREATE OR REPLACE FUNCTION c.s.g() RETURN '{{OWNER}}'",
            variant="direct",
        ),
        _sql_step(
            "governance",
            "CREATE OR REPLACE FUNCTION c.s.h() RETURN 1",
            variant="abac",
        ),
        _sql_step("functions", "CREATE OR REPLACE FUNCTION c.s.f() RETURN 2"),
    )
    found = validate.targets(plan, SCRATCH, "direct", {"OWNER": "me"})
    assert [(t.index, t.name) for t in found] == [(1, "c.s.g"), (3, "c.s.f")]
    assert found[0].sql == f"CREATE OR REPLACE FUNCTION {SCRATCH}.g() RETURN 'me'"
    assert [t.name for t in validate.targets(plan, SCRATCH, "abac")] == [
        "c.s.h",
        "c.s.f",
    ]


def test_targets_refuse_two_objects_with_one_name() -> None:
    plan = _plan(
        _sql_step("functions", "CREATE OR REPLACE FUNCTION c.tools.x() RETURN 1"),
        _sql_step(
            "metric_views",
            "CREATE OR REPLACE VIEW c.metrics.X WITH METRICS LANGUAGE YAML AS $$a$$",
        ),
    )
    with pytest.raises(validate.ValidateError, match="creates x"):
        validate.targets(plan, SCRATCH)


def test_targets_refuse_a_plan_with_nothing_to_validate() -> None:
    plan = _plan(_sql_step("schemas", "CREATE SCHEMA IF NOT EXISTS c.s"))
    with pytest.raises(validate.ValidateError, match="no function or metric view"):
        validate.targets(plan, SCRATCH)


# The run


def test_run_creates_each_target_then_drops_the_schema() -> None:
    client = FakeExecutor()
    result = validate.run(client, SCRATCH, [FN_A, FN_B, MV_C])
    assert result.ok
    assert client.statements == [
        validate.create_schema_sql(SCRATCH),
        FN_A.sql,
        FN_B.sql,
        MV_C.sql,
        f"DROP SCHEMA IF EXISTS {SCRATCH} CASCADE",
    ]
    assert client.statements[0].startswith(f"CREATE SCHEMA {SCRATCH} COMMENT ")
    assert [section for section, _ in client.executed] == [
        "validate",
        "functions",
        "functions",
        "functions",
        "validate",
    ]


def test_run_reports_every_failure_and_still_drops() -> None:
    client = FakeExecutor(fail_on=("fn_a", "mv_c"))
    result = validate.run(client, SCRATCH, [FN_A, FN_B, MV_C])
    assert not result.ok
    assert [f.target for f in result.failures] == [FN_A, MV_C]
    assert str(result.failures[0]) == (
        f"step 3 [functions] function {TOOLS_SCHEMA}.fn_a: "
        "statement FAILED: rejected fn_a"
    )
    assert FN_B.sql in client.statements
    assert client.statements[-1] == validate.drop_schema_sql(SCRATCH)


def test_ctrl_c_during_a_statement_drops_the_schema() -> None:
    client = FakeExecutor(interrupt_on="fn_b")
    with pytest.raises(KeyboardInterrupt):
        validate.run(client, SCRATCH, [FN_A, FN_B, MV_C])
    assert MV_C.sql not in client.statements
    assert client.statements[-1] == validate.drop_schema_sql(SCRATCH)


def test_ctrl_c_during_the_create_drops_the_schema() -> None:
    client = FakeExecutor(interrupt_on="CREATE SCHEMA")
    with pytest.raises(KeyboardInterrupt):
        validate.run(client, SCRATCH, [FN_A])
    assert client.statements[-1] == validate.drop_schema_sql(SCRATCH)
    assert FN_A.sql not in client.statements


@dataclass
class CancellingExecutor(FakeExecutor):
    """A ``FakeExecutor`` that can cancel its running statement, as
    ``LiveClient`` can. ``cancel_fails`` makes the cancel raise."""

    cancel_fails: bool = False

    def cancel_running(self) -> None:
        self.executed.append(("cancel", "cancel"))
        if self.cancel_fails:
            raise deploy.DeployError("cancel failed: NotFound")


def test_ctrl_c_during_a_statement_cancels_it_before_the_drop() -> None:
    client = CancellingExecutor(interrupt_on="fn_b")
    with pytest.raises(KeyboardInterrupt):
        validate.run(client, SCRATCH, [FN_A, FN_B, MV_C])
    assert client.statements[-3:] == [
        FN_B.sql,
        "cancel",
        validate.drop_schema_sql(SCRATCH),
    ]


def test_ctrl_c_during_the_create_cancels_it_before_the_drop() -> None:
    client = CancellingExecutor(interrupt_on="CREATE SCHEMA")
    with pytest.raises(KeyboardInterrupt):
        validate.run(client, SCRATCH, [FN_A])
    assert client.statements == [
        validate.create_schema_sql(SCRATCH),
        "cancel",
        validate.drop_schema_sql(SCRATCH),
    ]


def test_a_failed_cancel_still_drops_the_schema(
    capsys: pytest.CaptureFixture[str],
) -> None:
    client = CancellingExecutor(interrupt_on="fn_a", cancel_fails=True)
    with pytest.raises(KeyboardInterrupt):
        validate.run(client, SCRATCH, [FN_A], log=sys.stderr)
    assert client.statements[-1] == validate.drop_schema_sql(SCRATCH)
    assert "could not cancel the statement" in capsys.readouterr().err


def test_no_cancel_runs_without_a_ctrl_c() -> None:
    client = CancellingExecutor(fail_on=("fn_b",))
    validate.run(client, SCRATCH, [FN_A, FN_B])
    assert "cancel" not in client.statements


@dataclass
class RunningStatements:
    """Statement execution where a statement that contains ``hang_on`` stays
    RUNNING. Every call goes into ``calls`` in order."""

    hang_on: str
    calls: list[tuple[str, str]] = field(default_factory=list)

    def execute_statement(self, **kwargs: Any) -> StatementResponse:
        sql: str = kwargs["statement"]
        self.calls.append(("execute", sql))
        statement_id = f"st{len(self.calls)}"
        state = StatementState.RUNNING if self.hang_on in sql else None
        return StatementResponse(
            statement_id=statement_id,
            status=StatementStatus(state=state or StatementState.SUCCEEDED),
        )

    def get_statement(self, statement_id: str) -> StatementResponse:
        raise AssertionError("the Ctrl-C comes before the next poll")

    def cancel_execution(self, statement_id: str) -> None:
        self.calls.append(("cancel", statement_id))


def _ctrl_c(_: float) -> None:
    raise KeyboardInterrupt


def test_live_client_cancels_the_polled_statement_on_ctrl_c() -> None:
    statements = RunningStatements(hang_on="fn_b")
    workspace = SimpleNamespace(statement_execution=statements)
    client = deploy.LiveClient(
        workspace,  # type: ignore[arg-type]
        {deploy.WAREHOUSE_VAR: WH},
        sleep=_ctrl_c,
    )
    with pytest.raises(KeyboardInterrupt):
        validate.run(client, SCRATCH, [FN_A, FN_B, MV_C], log=sys.stderr)
    assert statements.calls[-3:] == [
        ("execute", FN_B.sql),
        ("cancel", "st3"),
        ("execute", validate.drop_schema_sql(SCRATCH)),
    ]
    assert client.running_statement is None


def test_live_client_has_nothing_to_cancel_after_a_finished_statement() -> None:
    statements = RunningStatements(hang_on="never")
    workspace = SimpleNamespace(statement_execution=statements)
    client = deploy.LiveClient(
        workspace,  # type: ignore[arg-type]
        {deploy.WAREHOUSE_VAR: WH},
    )
    client.execute_sql(validate.SECTION, FN_A.sql)
    client.cancel_running()
    assert statements.calls == [("execute", FN_A.sql)]


def test_a_schema_that_cannot_be_created_is_not_dropped() -> None:
    client = FakeExecutor(fail_on=("CREATE SCHEMA",))
    with pytest.raises(validate.ValidateError, match=f"cannot create {SCRATCH}"):
        validate.run(client, SCRATCH, [FN_A])
    assert client.statements == [validate.create_schema_sql(SCRATCH)]


def test_a_failed_drop_is_reported_with_the_command_to_run() -> None:
    client = FakeExecutor(fail_on=("DROP SCHEMA", "fn_b"))
    result = validate.run(client, SCRATCH, [FN_A, FN_B])
    assert not result.ok
    assert [f.target for f in result.failures] == [FN_B]
    assert result.cleanup_error is not None
    assert validate.drop_schema_sql(SCRATCH) in result.cleanup_error


def test_report_lists_each_failure_and_a_summary(
    capsys: pytest.CaptureFixture[str],
) -> None:
    result = validate.run(
        FakeExecutor(fail_on=("fn_a", "mv_c")), SCRATCH, [FN_A, FN_B, MV_C]
    )
    validate.report(result, sys.stdout)
    lines = capsys.readouterr().out.splitlines()
    assert lines == [
        f"FAILED step 3 [functions] function {TOOLS_SCHEMA}.fn_a: "
        "statement FAILED: rejected fn_a",
        f"FAILED step 5 [functions] metric view {METRICS_SCHEMA}.mv_c: "
        "statement FAILED: rejected mv_c",
        "validate: 2 of 3 statements failed",
    ]


# The CLI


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
    monkeypatch.setattr(validate.secrets, "token_hex", lambda _: "0a1b2c3d")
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


def test_cli_parses_the_deploy_options() -> None:
    args = _parser().parse_args(
        ["validate", "--governance", "direct", "--var", "A=1", "--profile", "p"]
    )
    assert args.plan == Path("semantic/databricks/deploy_plan.json")
    assert (args.governance, args.var, args.profile) == ("direct", ["A=1"], "p")
    assert not args.dry_run
