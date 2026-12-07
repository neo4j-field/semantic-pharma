"""Arm D tools: input shapes, the C3 envelope and the SQL they run."""

from __future__ import annotations

import dataclasses
import hashlib
import json
import re
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import duckdb
import pytest
import yaml

from pharma_eval.agent.config import ArmToolConfig, load_arms_config
from pharma_eval.agent.prompts import system_prompt
from pharma_eval.agent.sql_guard import check_read_only, semantic_fence
from pharma_eval.records import Arm
from pharma_semantic.databricks import tools
from pharma_semantic.databricks.common import (
    CERTIFICATION_TAG,
    JOIN_PATHS_FUNCTION,
    METRICS_SCHEMA,
    TOOLS_SCHEMA,
)
from pharma_semantic.databricks.context import BuildContext
from pharma_semantic.databricks.functions import compile_functions
from pharma_semantic.databricks.joins import join_edges
from pharma_semantic.shared.tool_contract import (
    ARM_D_FIXED_TOOL_SCHEMAS,
    ARM_N_TOOL_SCHEMAS,
    ARM_N_TOOLS,
    ROW_LIMIT,
    TIMEOUT_S,
    TUNED_D_TOOLS,
    Platform,
    ToolResult,
)

ARMS = Path(__file__).resolve().parents[2] / "eval" / "config" / "arms.yaml"
# The arms B2 ran: the sha256 of each system prompt and of each arms.yaml entry
# as canonical JSON, taken before the B3 arms were added.
B2_ARM_PINS = {
    Arm.WAREHOUSE: (
        "2bd16ce315b7831784a05ef1b9115cfdf5fda5faad6b3adb9fe9921c8684ab61",
        "13e0c9806492431478c648d0a468c2e581e800376ea6ad609786ac394291cf5c",
    ),
    Arm.DATABRICKS: (
        "3d9e302e4d927badd0568d0320c960222bfe90ac8718a9914614337b743c37fb",
        "3bf39611b45025ee8a818cc89a20227c5d597879016be2aa3d700d6317dc5437",
    ),
    Arm.NEO4J: (
        "d72e1a71c02cbd5bf8f6461d2547c4b35db70b51f487db271ed9fad33744131f",
        "cfc173b3bbbd9e78bec51e384e44ea31467f0f96204a7820ff66edf90fd125a7",
    ),
}

ACCOUNT = "pharma_demo.core.account"
PRESCRIBER = "pharma_demo.core.prescriber"
TERRITORY = "pharma_demo.core.territory"
PRODUCT = "pharma_demo.core.product"
BOM = "supply_demo.dbo.bom"
IC_ATTAINMENT = f"{METRICS_SCHEMA}.ic_attainment"
UC_VALUES = ("MANAGED", "FOREIGN", "METRIC_VIEW", "STRING", "YES")
MANAGED, FOREIGN, METRIC_VIEW, STRING, YES = UC_VALUES

_REL = "table_catalog table_schema table_name"
_TAG = "catalog_name schema_name table_name"
_FN = "specific_catalog specific_schema specific_name"
_CON = "constraint_catalog constraint_schema constraint_name"
UC_SCHEMA = {
    "tables": f"{_REL} table_type comment",
    "columns": f"{_REL} column_name full_data_type comment is_nullable "
    "ordinal_position",
    "table_tags": f"{_TAG} tag_name tag_value",
    "column_tags": f"{_TAG} column_name tag_name tag_value",
    "table_constraints": f"{_REL} constraint_name constraint_type",
    "views": f"{_REL} view_definition",
    "routines": f"{_FN} routine_name full_data_type comment routine_definition",
    "parameters": f"{_FN} parameter_name full_data_type comment parameter_default "
    "ordinal_position",
    "referential_constraints": f"{_CON} unique_constraint_catalog "
    "unique_constraint_schema unique_constraint_name",
    "key_column_usage": f"{_CON} {_REL} column_name ordinal_position "
    "position_in_unique_constraint",
}
CONSTRAINT = re.compile(
    r"ALTER TABLE (\S+) ADD CONSTRAINT (\w+) (PRIMARY KEY|FOREIGN KEY) "
    r"\(`(\w+)`\)(?: REFERENCES (\S+))?;"
)


class FakeError(Exception):
    pass


@dataclass
class Rows:
    columns: list[str]
    rows: list[list[Any]]
    truncated: bool = False


@dataclass
class Principal:
    name: str


@dataclass
class Ctx:
    principal: Principal = field(default_factory=lambda: Principal("sp-supply-planner"))


@dataclass
class FakeExecutor:
    result: Rows = field(default_factory=lambda: Rows(["a"], [[1]]))
    fail: str | None = None
    calls: list[tuple[str, Any, int, int]] = field(default_factory=list)
    parameters: list[Mapping[str, object] | None] = field(default_factory=list)
    """The ``parameters`` of each call, beside ``calls``."""

    def execute(
        self,
        sql: str,
        principal: Any,
        max_rows: int,
        timeout_s: int,
        *,
        parameters: Mapping[str, object] | None = None,
    ) -> Rows:
        self.calls.append((sql, principal, max_rows, timeout_s))
        self.parameters.append(parameters)
        if self.fail:
            raise FakeError(self.fail)
        return self.result


def _strings(value: Any) -> Iterator[str]:
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        yield from _strings([*value.get("tags", ()), *value.values()])
    elif isinstance(value, list | tuple):
        for item in value:
            yield from _strings(item)


@dataclass
class UcExecutor:
    con: duckdb.DuckDBPyConnection
    docs: dict[str, list[list[Any]]]
    calls: list[str] = field(default_factory=list)

    def execute(
        self,
        sql: str,
        principal: Any,
        max_rows: int,
        timeout_s: int,
        *,
        parameters: Mapping[str, object] | None = None,
    ) -> Rows:
        self.calls.append(sql)
        if sql in self.docs:
            return Rows(["name", "comment"], self.docs[sql])
        cur = self.con.execute(sql.replace("system.information_schema.", "uc."))
        return Rows([d[0] for d in cur.description], [list(r) for r in cur.fetchall()])


@pytest.fixture(scope="module")
def uc(compiled: Path) -> UcExecutor:
    meta = json.loads((compiled / "uc_metadata.json").read_text())
    rows: dict[str, list[tuple[Any, ...]]] = {table: [] for table in UC_SCHEMA}
    docs: dict[str, list[list[Any]]] = {}
    for t in meta["tables"]:
        parts, foreign = t["uc_name"].split("."), tools.is_foreign_object(t["uc_name"])
        kind, comment = (FOREIGN, None) if foreign else (MANAGED, t["comment"])
        rows["tables"].append((*parts, kind, comment))
        for i, (col, text) in enumerate(t["columns"].items(), 1):
            col_comment = None if foreign else text
            rows["columns"].append((*parts, col, STRING, col_comment, YES, i))
        if foreign:
            doc_rows = [[None, t["comment"]], *map(list, t["columns"].items())]
            docs[tools.docs_sql(t["uc_name"])] = doc_rows
    for path in sorted((compiled / "metric_views").glob("*.yaml")):
        view = (*METRICS_SCHEMA.split("."), path.stem)
        text = path.read_text()
        rows["tables"].append((*view, METRIC_VIEW, yaml.safe_load(text)["comment"]))
        rows["views"].append((*view, text))
    tags = [(n, CERTIFICATION_TAG, v) for n, v in meta["certification"].items()]
    tags += [(n, k, v) for n, kv in meta["policy_tags"].items() for k, v in kv.items()]
    domains = meta["domains"]
    tags += [(n, d["tag_key"], None) for d in domains for n in _domain_objects(d)]
    for name, key, value in tags:
        table = "table_tags" if name.count(".") == 2 else "column_tags"
        rows[table].append((*name.split("."), key, value))
    pks: dict[str, tuple[str, ...]] = {}
    sql = (compiled / "sql" / "20_constraints.sql").read_text()
    for table, name, kind, col, ref in CONSTRAINT.findall(sql):
        parts = table.split(".")
        rows["table_constraints"].append((*parts, name, kind))
        usage = (*parts[:2], name, *parts, col, 1, 1 if ref else None)
        rows["key_column_usage"].append(usage)
        if ref:
            rows["referential_constraints"].append((*parts[:2], name, *pks[ref]))
        else:
            pks[table] = (*parts[:2], name)
    con = duckdb.connect()
    con.execute("CREATE SCHEMA uc")
    for table, cols in UC_SCHEMA.items():
        types = [f"{c} {'INT' if 'position' in c else 'VARCHAR'}" for c in cols.split()]
        con.execute(f"CREATE TABLE uc.{table} ({', '.join(types)})")
        insert = f"INSERT INTO uc.{table} VALUES ({', '.join('?' * len(types))})"  # noqa: S608 - names from UC_SCHEMA
        if rows[table]:
            con.executemany(insert, rows[table])
    return UcExecutor(con, docs)


def _domain_objects(domain: dict[str, Any]) -> list[str]:
    return [*domain["tables"], *domain["metric_views"]]


def _context(uc: UcExecutor, objects: list[str]) -> ToolResult:
    uc.calls.clear()
    out = tools.configure(uc).handlers()["uc_get_context"]({"objects": objects}, Ctx())
    tools._configured = None
    assert out.error is None, out.error
    return out


def _arm_d_tools(arm: str = "D") -> dict[str, str | None]:
    arms = yaml.safe_load(ARMS.read_text())["arms"][arm]["tools"]
    return {t["name"]: t.get("mirrors") for t in arms if t["name"] != "genie_ask"}


def test_tool_names_match_the_harness_arm_d_tools() -> None:
    base = _arm_d_tools()
    assert set(tools.TOOL_NAMES) == {*base, *TUNED_D_TOOLS}
    assert list(_arm_d_tools("T")) == [*base, "uc_get_context"]
    for tool in tools.MIRRORED:
        mirrors = _arm_d_tools()[tool.tool]
        assert mirrors == (tool.function if tool.function in ARM_N_TOOLS else None)


@pytest.mark.parametrize("tool", tools.MIRRORED, ids=lambda t: t.tool)
def test_mirrored_inputs_match_the_tool_schema(tool: tools.MirroredTool) -> None:
    shape = ARM_D_FIXED_TOOL_SCHEMAS.get(tool.tool) or ARM_N_TOOL_SCHEMAS[tool.function]
    schema = shape.input_schema
    assert [p.name for p in tool.params] == list(schema["properties"])
    assert {p.name for p in tool.params if p.required} == set(schema["required"])
    for p in tool.params:
        assert p.json_type == schema["properties"][p.name]["type"]


def test_mirrored_tools_match_the_compiled_functions(ctx: BuildContext) -> None:
    compiled = {
        f.name: f for f in compile_functions(ctx, join_edges(ctx.kb, ctx.catalog))
    }
    assert {t.function for t in tools.MIRRORED} == set(compiled)
    for tool in tools.MIRRORED:
        fn = compiled[tool.function]
        assert fn.fq_name == tool.fq_function
        assert [(p.name, p.required, p.json_type) for p in fn.params] == [
            (p.name, p.required, p.json_type) for p in tool.params
        ]


def test_mirrored_call_records_principal_and_start_time() -> None:
    executor = FakeExecutor(Rows(["finding", "decision"], [["summary", "allow"]], True))
    handlers = tools.DatabricksTools(executor, (FakeError,)).handlers()
    out = handlers["uc_check_policy"](
        {
            "tables": ["pharma_demo.raw_3p.pathpt_lvl"],
            "role": "MARKET_ACCESS",
            "purpose": "x",
        },
        Ctx(),
    )
    assert out.error is None
    sql, principal, max_rows, timeout_s = executor.calls[0]
    assert sql == (
        "SELECT * FROM pharma_semantic.tools.check_policy("
        "ARRAY('pharma_demo.raw_3p.pathpt_lvl'), 'MARKET_ACCESS', 'x')"
    )
    assert principal.name == "sp-supply-planner"
    assert (max_rows, timeout_s) == (ROW_LIMIT, TIMEOUT_S)
    assert out.result["rows"] == [{"finding": "summary", "decision": "allow"}]
    assert out.meta.platform == Platform.DATABRICKS
    assert out.meta.truncated is True
    assert out.meta.rows_returned == 1
    [stmt] = out.meta.sql
    assert stmt.principal == "sp-supply-planner"
    assert stmt.started_at and stmt.started_at.endswith("+00:00")
    assert stmt.sql == sql
    assert stmt.rows_returned == 1


def test_optional_inputs_become_null() -> None:
    """Revision 3.1, "P5 and P6 inputs": a typed NULL parameter."""
    executor = FakeExecutor()
    handlers = tools.DatabricksTools(executor).handlers()
    handlers["uc_trace_supply_exposure"]({"supplier_id": "SUP-014"}, Ctx())
    assert executor.calls[0][0].endswith(
        "trace_supply_exposure("
        "CAST(:supplier_id AS STRING), CAST(:material_id AS STRING))"
    )
    assert executor.parameters == [{"supplier_id": "SUP-014", "material_id": None}]


def test_quotes_are_escaped() -> None:
    executor = FakeExecutor()
    handlers = tools.DatabricksTools(executor).handlers()
    handlers["uc_get_reference"]({"set_name": "x' OR 1=1 --"}, Ctx())
    sql = executor.calls[0][0]
    check_read_only(sql)
    assert "'x\\' OR 1=1 --'" in sql or "'x'' OR 1=1 --'" in sql


def test_failed_statement_is_recorded() -> None:
    executor = FakeExecutor(fail="PERMISSION_DENIED")
    handlers = tools.DatabricksTools(executor, (FakeError,)).handlers()
    out = handlers["uc_shortest_bom_path"](
        {"material_id": "RM-221", "finished_good": "FG-1001"}, Ctx()
    )
    assert out.result is None
    assert out.error == "PERMISSION_DENIED"
    [stmt] = out.meta.sql
    assert stmt.error == "PERMISSION_DENIED"
    assert stmt.principal == "sp-supply-planner"
    assert stmt.started_at
    assert "error" in out.to_dict()


@pytest.mark.parametrize(
    ("name", "tool_input", "match"),
    [
        ("uc_shortest_bom_path", {"material_id": "RM-221"}, ""),
        ("uc_shortest_bom_path", {"material_id": "", "finished_good": "F"}, "required"),
        ("uc_trace_supply_exposure", {"supplier_id": ""}, "supplier_id is required"),
        ("uc_get_reference", {"set_name": 3}, ""),
        ("uc_check_policy", {"tables": "t", "role": "r", "purpose": "p"}, ""),
        ("uc_trace_supply_exposure", {"supplier_id": "S", "extra": 1}, ""),
        ("uc_describe", {"object": "core.account"}, ""),
        ("uc_describe", {"object": "a.b.c; DROP TABLE x"}, ""),
        ("uc_get_context", {"objects": []}, "1 to 8"),
        ("uc_get_context", {"objects": [ACCOUNT] * 9}, "1 to 8"),
        ("uc_get_context", {"objects": [ACCOUNT, "core.account"]}, "full name"),
        ("uc_get_context", {"objects": ["a.b.c; DROP TABLE x"]}, "full name"),
        ("uc_get_context", {"objects": ACCOUNT}, "list of strings"),
        ("uc_get_context", {"objects": [1]}, "list of strings"),
        ("uc_get_context", {"objects": [ACCOUNT]}, "domain tags"),
    ],
)
def test_bad_input_returns_an_error_without_sql(
    name: str, tool_input: dict[str, Any], match: str
) -> None:
    executor = FakeExecutor()
    out = tools.DatabricksTools(executor).handlers()[name](tool_input, Ctx())
    assert out.error is not None and match in out.error, out.error
    assert out.result is None
    assert not executor.calls
    assert out.meta.sql == []


def test_every_tool_sql_passes_the_harness_guard() -> None:
    executor = FakeExecutor(
        Rows(["section", "name", "data_type", "comment", "value"], [])
    )
    handlers = tools.DatabricksTools(executor).handlers()
    handlers["uc_describe"]({"object": "pharma_semantic.metrics.paid_rate"}, Ctx())
    handlers["uc_describe"]({"object": "supply_demo.dbo.bom"}, Ctx())
    handlers["uc_trace_supply_exposure"]({"supplier_id": "SUP-014"}, Ctx())
    handlers["uc_shortest_bom_path"]({"material_id": "a", "finished_good": "b"}, Ctx())
    handlers["uc_get_reference"]({"set_name": "lead_times", "key": "API"}, Ctx())
    handlers["uc_check_policy"]({"tables": [], "role": "r", "purpose": "p"}, Ctx())
    assert len(executor.calls) == 7
    for sql, *_ in executor.calls:
        check_read_only(sql)


FACTS = ["section", "name", "data_type", "comment", "value"]


def _describe(executor: Any, obj: str) -> dict[str, Any]:
    out = tools.DatabricksTools(executor).uc_describe({"object": obj}, Ctx())
    assert out.error is None, out.error
    result: dict[str, Any] = out.result
    return result


def test_uc_describe_folds_facts() -> None:
    """Contract revision 3.1, "P2 tags and constraints": D's P2 reads no tag
    or constraint live from the information schema."""
    rows: list[list[Any]] = [
        ["column", "acct_id", "string", "Account key", "NO"],
        ["object", "account", "MANAGED", "Customer accounts", None],
    ]
    executor = FakeExecutor(Rows(FACTS, rows))
    result = _describe(executor, ACCOUNT)
    assert result["found"] is True
    assert result["comment"] == "Customer accounts"
    assert result["columns"][0]["name"] == "acct_id"
    assert "table_name = 'account'" in executor.calls[0][0]
    for view in ("table_tags", "column_tags", "table_constraints"):
        assert view not in executor.calls[0][0]


@pytest.mark.parametrize("obj", ["a.b.c", PRESCRIBER])
def test_uc_describe_reports_a_missing_object(obj: str) -> None:
    """A missing object keeps ``found`` false, with no tags or constraints."""
    result = _describe(FakeExecutor(Rows(FACTS, [])), obj)
    assert result["found"] is False
    assert (result["object"], result["tags"], result["constraints"]) == (obj, {}, [])


def test_p2_tags_and_constraints_are_the_shared_ones(uc: UcExecutor) -> None:
    """Contract revision 3.1, "P2 tags and constraints", in N's shape (b3
    c36fbb16): the exact knowledge name, found case-free, gives the shared
    tags and keys. ``object`` and each ``references`` are D's UC names
    through ``uc_table`` (steps.md "Lane C round 4 review")."""
    result = _describe(uc, "PHARMA_DEMO.Core.Prescriber")
    assert result["object"] == PRESCRIBER
    assert result["tags"] == {CERTIFICATION_TAG: "certified"}
    assert result["constraints"] == [
        {"type": "PRIMARY KEY", "columns": ["prscrbr_me"], "references": None},
        {"type": "FOREIGN KEY", "columns": ["account_id"], "references": ACCOUNT},
        {"type": "FOREIGN KEY", "columns": ["terr_id"], "references": TERRITORY},
    ]
    patients = _describe(uc, "pharma_demo.raw_3p.pathpt_lvl")
    assert patients["tags"] == {
        "pharma_policy_pol_dua_01": "deny",
        "pharma_policy_pol_phi_02": "mask",
    }
    tagged = {c["name"]: c["tags"] for c in patients["columns"] if c["tags"]}
    assert tagged == {"pat_key": {"pharma_policy_pol_phi_02": "mask"}}
    assert patients["constraints"] == []


def test_p2_names_are_the_run_s_uc_names(monkeypatch: pytest.MonkeyPatch) -> None:
    """steps.md "Lane C round 4 review": D names ``object`` and each
    ``references`` in the run's UC catalogs."""
    monkeypatch.setenv("PHARMA_DBX_DATA_CATALOG", "bench_data")
    rows = [["object", "prescriber", MANAGED, "Prescribers", None]]
    executor = FakeExecutor(Rows(FACTS, rows))
    result = _describe(executor, "bench_data.core.prescriber")
    assert "table_catalog = 'bench_data'" in executor.calls[0][0]
    assert result["object"] == "bench_data.core.prescriber"
    references = [c["references"] for c in result["constraints"]]
    assert references == [None, "bench_data.core.account", "bench_data.core.territory"]


def test_p2_lookup_raises_on_names_that_differ_only_in_case(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """dbx-layer-4 review NIT 2: the case-free lookup never lets one knowledge
    name hide another that differs only in case."""
    kb = SimpleNamespace(metrics=lambda: ["paid_rate", "Paid_Rate"])
    monkeypatch.setattr(tools, "load_knowledge", lambda: kb)
    monkeypatch.setattr(tools, "_knowledge_tables", lambda kb: [])
    tools._knowledge_objects.cache_clear()
    try:
        with pytest.raises(ValueError, match="differ only in case") as raised:
            tools._knowledge_objects()
    finally:
        tools._knowledge_objects.cache_clear()
    assert "paid_rate" in str(raised.value) and "Paid_Rate" in str(raised.value)


@pytest.mark.parametrize(
    ("obj", "tags"),
    [
        (f"{METRICS_SCHEMA}.paid_rate", {CERTIFICATION_TAG: "certified"}),
        (f"{METRICS_SCHEMA}.paid_rate_rep_v1", {}),
        ("pharma_demo.core.not_in_knowledge", {}),
        (f"{TOOLS_SCHEMA}.certified_query", {}),
    ],
)
def test_p2_of_a_metric_or_other_object(obj: str, tags: dict[str, str]) -> None:
    """Revision 3.1: a metric gets its certification tag and no constraints. A
    UC object that is no knowledge table or metric, such as a certified query's
    function, gets no tags and no constraints."""
    rows = [
        ["column", "x", "string", None, "YES"],
        ["object", obj.rpartition(".")[2], MANAGED, None, None],
    ]
    result = _describe(FakeExecutor(Rows(FACTS, rows)), obj)
    assert (result["object"], result["tags"], result["constraints"]) == (obj, tags, [])
    assert result["columns"][0]["tags"] == {}


def _linked(paths: list[set[str]], start: str, end: str) -> bool:
    """Whether approved paths, each given as the tables its steps read, link
    ``start`` to ``end`` alone or in a chain without a repeat: consecutive
    paths share a table. The walk reads only the YAML, never P4."""
    seen, todo = {start}, [start]
    while todo:
        table = todo.pop()
        for tables in paths:
            if table in tables and (new := tables - seen):
                seen |= new
                todo.extend(new)
    return end in seen


def test_linked_walks_a_chain_and_refuses_unlinked_tables() -> None:
    """The chain step decides: ``a`` reaches ``c`` only through ``b``."""
    paths = [{"a", "b"}, {"b", "c"}, {"x", "y"}]
    assert _linked(paths, "a", "c") and _linked(paths, "c", "a")
    assert not _linked(paths, "a", "x")
    assert not _linked(paths, "a", "lonely") and not _linked(paths, "lonely", "a")


def test_p2_names_are_usable_by_run_sql_uc_describe_and_uc_join_path(
    uc: UcExecutor, compiled: Path, plan: dict[str, Any], ctx: BuildContext
) -> None:
    """Contract revision 3.6, "P2 names usable": for every FK in the plan, each
    ``object`` and ``references`` name D's P2 gives is a table name D's
    ``run_sql`` accepts and ``uc_describe`` finds under the same name, and
    ``uc_join_path`` links the two. P4 is skipped only for an FK whose tables
    no approved path in ``join_paths.yaml`` links, alone or in a chain, and
    that skip set is exactly the four FKs N's test asserts (steps.md "P4 skip
    set"). When single approved paths read both tables, P4 finds them
    directly: ``chained`` is false and every such path is among the results
    (contract 3.6, seq's SHOULD)."""
    from .test_join_path import DuckExecutor  # noqa: PLC0415 - it imports this module

    meta = json.loads((compiled / "uc_metadata.json").read_text())
    fks = meta["constraints"]["foreign_keys"]
    steps = [s["sql"] for s in plan["steps"] if s["section"] == "constraints"]
    assert fks and len(fks) == sum(" FOREIGN KEY (" in s for s in steps)
    fence = semantic_fence()
    functions = (compiled / "sql" / "60_functions.sql").read_text(encoding="utf-8")
    head = f"CREATE OR REPLACE FUNCTION {JOIN_PATHS_FUNCTION}("
    [create] = [s for s in functions.split(";\n") if head in s]
    body = create.split("\nRETURN\n", 1)[1].rstrip().rstrip(";")
    p4 = tools.DatabricksTools(DuckExecutor(body))
    paths = ctx.kb.join_paths
    reads = [{s.rpartition(".")[0].casefold() for s in p.steps} for p in paths]
    skipped = set()
    for fk in fks:
        p2 = _describe(uc, fk["table"])
        refs = [c["references"] for c in p2["constraints"] if c["references"]]
        assert fk["references"] in refs, fk
        for name in [p2["object"], *refs]:
            sql = f"SELECT * FROM {name} LIMIT 1"  # noqa: S608 - names from D's P2
            check_read_only(sql)
            assert fence.refusal(sql) is None, name
            again = _describe(uc, name)
            assert again["found"] and again["object"] == name, name
        if not _linked(reads, fk["table"].casefold(), fk["references"].casefold()):
            short = [n.split(".", 1)[1] for n in (fk["table"], fk["references"])]
            skipped.add(f"{short[0]}.{fk['column']} -> {short[1]}")
            continue
        tool_input = {"from": p2["object"], "to": fk["references"]}
        out = p4.uc_join_path(tool_input, Ctx())
        assert out.error is None and out.result["paths"], (tool_input, out.error)
        ends = {fk["table"].casefold(), fk["references"].casefold()}
        if direct := {p.name for p, t in zip(paths, reads, strict=True) if ends <= t}:
            found = {p["name"] for p in out.result["paths"]}
            assert out.result["chained"] is False and direct <= found, tool_input
    assert skipped == {
        "core.prescriber.terr_id -> core.territory",
        "raw_3p.clmlns_adj.plan_id -> core.payer_spine",
        "raw_3p.clmlns_adj.prod_ndc11 -> core.product",
        "raw_3p.rxt_wkly.prod_ndc11 -> core.product",
    }


def test_factory_without_executor_returns_an_error() -> None:
    tools._configured = None
    out = tools.tool_handler("uc_describe")({"object": "a.b.c"}, Ctx())
    assert out.error and "no Databricks executor" in out.error


def test_factory_uses_the_configured_executor() -> None:
    executor = FakeExecutor()
    tools.configure(executor, (FakeError,))
    try:
        out = tools.tool_handler("uc_get_reference")({"set_name": "lead_times"}, Ctx())
    finally:
        tools._configured = None
    assert out.error is None
    assert executor.calls


def test_factory_rejects_unknown_names() -> None:
    with pytest.raises(KeyError):
        tools.tool_handler("genie_ask")


def test_uc_get_context_describes_each_object_in_one_select(
    uc: UcExecutor, compiled: Path
) -> None:
    out = _context(uc, [TERRITORY, BOM, ACCOUNT])
    assert len(uc.calls) == 2
    assert uc.calls[1] == tools.docs_sql(BOM)
    for sql in uc.calls:
        check_read_only(sql)
    assert [s.principal for s in out.meta.sql] == ["sp-supply-planner"] * 2
    assert out.result["truncated"] is False
    objects = out.result["objects"]
    assert [o["object"] for o in objects] == [TERRITORY, BOM, ACCOUNT]
    meta = json.loads((compiled / "uc_metadata.json").read_text())
    comments = {t["uc_name"]: t["comment"] for t in meta["tables"]}
    assert [o["comment"] for o in objects] == [comments[o["object"]] for o in objects]
    assert objects[2]["constraints"] == [{"name": "account_pk", "type": "PRIMARY KEY"}]
    assert objects[2]["tags"][CERTIFICATION_TAG] == meta["certification"][ACCOUNT]


def test_uc_get_context_lists_fk_joins_between_the_objects(uc: UcExecutor) -> None:
    out = _context(uc, [PRESCRIBER, ACCOUNT, PRODUCT])
    assert out.result["joins"] == (f"{PRESCRIBER}.account_id = {ACCOUNT}.account_id",)
    assert _context(uc, [PRODUCT, ACCOUNT]).result["joins"] == ()


def test_uc_get_context_lists_metric_views_of_the_object_domains(
    uc: UcExecutor, compiled: Path
) -> None:
    meta = json.loads((compiled / "uc_metadata.json").read_text())
    assert tools.configure(uc).domain_tags == {d["tag_key"] for d in meta["domains"]}
    tools._configured = None
    objects = [ACCOUNT, IC_ATTAINMENT]
    domains = [d for d in meta["domains"] if set(_domain_objects(d)) & set(objects)]
    names = {v for d in domains for v in d["metric_views"]} - {IC_ATTAINMENT}
    days_of_supply = f"{METRICS_SCHEMA}.days_of_supply"
    assert meta["certification"][days_of_supply] == meta["certification"][ACCOUNT]
    assert names and days_of_supply not in names
    comments = {
        f"{METRICS_SCHEMA}.{p.stem}": yaml.safe_load(p.read_text())["comment"]
        for p in (compiled / "metric_views").glob("*.yaml")
    }
    expected = tuple({"name": n, "comment": comments[n]} for n in sorted(names))
    assert _context(uc, objects).result["metric_views"] == expected


def test_uc_get_context_adds_no_knowledge(uc: UcExecutor) -> None:
    held: list[list[Any]] = [
        uc.con.execute(f"FROM uc.{t}").fetchall() for t in UC_SCHEMA
    ]
    known = {v for rows in [*held, *uc.docs.values()] for r in rows for v in r}
    known |= {".".join(r[:3]) for r in held[0]}
    objects = [PRESCRIBER, ACCOUNT, TERRITORY, BOM, IC_ATTAINMENT]
    result = _context(uc, objects).result
    assert result["joins"]
    for edge in result["joins"]:
        assert set(edge.split(" = ")) <= {".".join(r[3:7]) for r in held[-1]}, edge
    rest = {k: v for k, v in result.items() if k != "joins"}
    assert set(_strings(rest)) - known - set(objects) - set(UC_VALUES) == set()


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def test_arm_t_adds_only_uc_get_context_and_the_b2_arms_are_pinned() -> None:
    arms, entries = load_arms_config(ARMS), yaml.safe_load(ARMS.read_text())["arms"]
    pins = {
        arm: (
            _sha256(system_prompt(arms[arm].prompt)),
            _sha256(json.dumps(entries[arm], sort_keys=True)),
        )
        for arm in B2_ARM_PINS
    }
    assert pins == B2_ARM_PINS
    base, tuned = arms[Arm.DATABRICKS], arms[Arm.TUNED]
    extra = ArmToolConfig("uc_get_context", base.tools[1].impl)
    assert tuned.tools == (*base.tools, extra)
    line = f"- uc_get_context: {ARM_D_FIXED_TOOL_SCHEMAS['uc_get_context'].description}"
    assert line in system_prompt("databricks_tuned")


def test_uc_context_is_a_frozen_dataclass() -> None:
    fields = [f.name for f in dataclasses.fields(tools.UcContext)]
    assert fields == ["objects", "joins", "metric_views", "truncated"]
    with pytest.raises(dataclasses.FrozenInstanceError):
        tools.UcContext((), (), (), False).joins = ()  # type: ignore[misc]
    capped = FakeExecutor(Rows(["obj"], [], truncated=True))
    tagged = tools.DatabricksTools(capped, (), frozenset({"pharma_demo_core"}))
    out = tagged.uc_get_context({"objects": [ACCOUNT]}, Ctx())
    assert out.result["truncated"] is True
