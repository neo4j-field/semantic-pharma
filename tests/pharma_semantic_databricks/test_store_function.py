"""D's store function, which P1 reads with its owner's rights (dbx-layer-9b,
the dbx-layer-9 review MUST 3)."""

from __future__ import annotations

from pathlib import Path

import pytest
import sqlglot
from sqlglot import exp

from pharma_eval.agent.base_tools import BaseTools
from pharma_eval.agent.cli import _registries
from pharma_eval.agent.config import Principal, load_arms_config
from pharma_eval.agent.fakes import FakeGenieClient, FakeSqlBackend, dry_run_catalog
from pharma_eval.agent.genie import GenieAdapter
from pharma_eval.agent.registry import ToolContext
from pharma_eval.records import Arm, Role
from pharma_infra.core.names import PHARMA_ROLES
from pharma_infra.core.templates import sql_statements
from pharma_infra.databricks.grants import GRANTS_PHARMA_SQL
from pharma_semantic.databricks.common import (
    CONTEXT_STORE,
    CONTEXT_STORE_FUNCTION,
    JOIN_PATHS_FUNCTION,
)
from pharma_semantic.shared.tool_contract import Platform
from pharma_settings.resources import DEFAULT_NAMES

ROOT = Path(__file__).resolve().parents[2]
CALLER = ("current_user", "session_user", "is_account_group_member", "is_member")
LAYER, SCHEMA, NAME = CONTEXT_STORE_FUNCTION.split(".")
FORMS = {
    "fully qualified": f"{CONTEXT_STORE_FUNCTION}()",
    "backticked": f"`{LAYER}`.`{SCHEMA}`.`{NAME}`()",
}


def _create(compiled: Path, function: str) -> str:
    sql = (compiled / "sql" / "60_functions.sql").read_text(encoding="utf-8")
    [create] = [s for s in sql.split(";\n") if f"FUNCTION {function}(" in s]
    return create


def test_the_store_function_reads_every_store_table_for_any_caller(
    compiled: Path,
) -> None:
    """Rule 1 [seq C1]: no argument, no filter and no caller function."""
    create = _create(compiled, CONTEXT_STORE_FUNCTION)
    head, body = create.split("\nRETURN\n", 1)
    assert f"FUNCTION {CONTEXT_STORE_FUNCTION}(\n\n)" in head
    assert not any(word in body.lower() for word in CALLER)
    [select] = sqlglot.parse(body, read="databricks")
    assert select is not None
    assert not list(select.find_all(exp.Where))
    tables = {".".join(p.name for p in t.parts) for t in select.find_all(exp.Table)}
    assert tables == set(CONTEXT_STORE)


def _execute_grants(role: str) -> set[str]:
    """The objects ``role`` holds EXECUTE on in the rendered grants."""
    out = set()
    for statement in sql_statements(GRANTS_PHARMA_SQL, {"ROLE": role}):
        privileges, _, rest = statement.removeprefix("GRANT ").partition(" ON ")
        if "EXECUTE" in privileges.replace(",", " ").split():
            out.add(rest.split(" TO ")[0].split()[-1])
    return out


@pytest.mark.parametrize("role", PHARMA_ROLES)
def test_a_role_that_can_call_join_paths_can_call_the_store(role: str) -> None:
    """Rule 3: the grants are unchanged and already reach the new function."""
    objects = _execute_grants(role)

    def can_call(fn: str) -> bool:
        return any(fn == o or fn.startswith(f"{o}.") for o in objects)

    assert can_call(DEFAULT_NAMES.physical(JOIN_PATHS_FUNCTION))
    assert can_call(DEFAULT_NAMES.physical(CONTEXT_STORE_FUNCTION))


@pytest.mark.parametrize("form", FORMS.values(), ids=FORMS.keys())
def test_every_arm_run_sql_refuses_the_store_function(form: str) -> None:
    """Rule 4 [seq M1]: W, K and N through the policy fence, D through
    ``RUN_SQL_FENCED_ARMS``. The backend never sees the statement. A bare or
    two-part name is not tested: the session pins the catalog to pharma_demo and
    the guard allows only one SELECT, so such a name cannot reach pharma_semantic.
    """
    arms = [Arm.WAREHOUSE, Arm.KNOWLEDGE, Arm.NEO4J, Arm.DATABRICKS]
    backend = FakeSqlBackend(Platform.DATABRICKS)
    base = BaseTools(dry_run_catalog(), backend)
    adapter = GenieAdapter("space", lambda p: FakeGenieClient(), sleep=lambda s: None)
    config = load_arms_config(ROOT / "eval/config/arms.yaml")
    principal = Principal(role=Role.FIELD_SALES, name="sp-test")
    ctx = ToolContext(
        run_id="t",
        question_id="Q1",
        role=Role.FIELD_SALES,
        principal=principal,
        purpose=("market_share_analysis",),
    )
    sql = f"SELECT * FROM {form}"  # noqa: S608 - a fixed function name
    for arm, registry in _registries(config, arms, base, adapter.handler).items():
        out = registry.dispatch("run_sql", {"sql": sql}, ctx)
        assert out.error is not None, arm
        assert out.error.startswith("permission denied"), arm
    assert backend.calls == []
