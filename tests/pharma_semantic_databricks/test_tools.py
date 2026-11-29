"""Arm D tools: input shapes, the C3 envelope and the SQL they run."""

from __future__ import annotations

import dataclasses
import hashlib
import json
import re
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import duckdb
import pytest
import yaml

from pharma_eval.agent.config import ArmToolConfig, load_arms_config
from pharma_eval.agent.prompts import system_prompt
from pharma_eval.agent.sql_guard import check_read_only
from pharma_eval.records import Arm
from pharma_semantic.databricks import tools
from pharma_semantic.databricks.common import CERTIFICATION_TAG, METRICS_SCHEMA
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
TUNED_ARMS = ARMS.parent / "tuned-d" / "arms.yaml"
BASE_ARMS_SHA256 = "0" * 64
"""The untuned arms file, which tuning arm D must leave byte for byte."""
BASE_D_PROMPT_SHA256 = "0" * 64
"""Untuned arm D's system prompt, rendered from the untuned arms file."""

ACCOUNT = "pharma_demo.core.account"
PRESCRIBER = "pharma_demo.core.prescriber"
TERRITORY = "pharma_demo.core.territory"
PRODUCT = "pharma_demo.core.product"
BOM = "supply_demo.dbo.bom"
IC_ATTAINMENT = f"{METRICS_SCHEMA}.ic_attainment"

FIXED_UC_VALUES = frozenset(
    {"MANAGED", "FOREIGN", "METRIC_VIEW", "STRING", "YES", "PRIMARY KEY", "FOREIGN KEY"}
)
"""The UC enum spellings the information schema rows carry: table types, the
column type, nullability and constraint types."""

UC_SCHEMA: dict[str, tuple[str, ...]] = {
    "tables": ("table_catalog", "table_schema", "table_name", "table_type", "comment"),
    "columns": (
        *("table_catalog", "table_schema", "table_name", "column_name"),
        *("full_data_type", "comment", "is_nullable", "ordinal_position"),
    ),
    "table_tags": ("catalog_name", "schema_name", "table_name", "tag_name", "tag_value"),
    "column_tags": (
        *("catalog_name", "schema_name", "table_name", "column_name"),
        *("tag_name", "tag_value"),
    ),
    "table_constraints": (
        *("table_catalog", "table_schema", "table_name"),
        *("constraint_name", "constraint_type"),
    ),
    "views": ("table_catalog", "table_schema", "table_name", "view_definition"),
    "routines": (
        *("specific_catalog", "specific_schema", "specific_name", "routine_name"),
        *("full_data_type", "comment", "routine_definition"),
    ),
    "parameters": (
        *("specific_catalog", "specific_schema", "specific_name", "parameter_name"),
        *("full_data_type", "comment", "parameter_default", "ordinal_position"),
    ),
    "referential_constraints": (
        *("constraint_catalog", "constraint_schema", "constraint_name"),
        *("unique_constraint_catalog", "unique_constraint_schema"),
        "unique_constraint_name",
    ),
    "key_column_usage": (
        *("constraint_catalog", "constraint_schema", "constraint_name"),
        *("table_catalog", "table_schema", "table_name", "column_name"),
        *("ordinal_position", "position_in_unique_constraint"),
    ),
}
"""The ``system.information_schema`` tables the arm D tools read, with the
columns they name."""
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

    def execute(self, sql: str, principal: Any, max_rows: int, timeout_s: int) -> Rows:
        self.calls.append((sql, principal, max_rows, timeout_s))
        if self.fail:
            raise FakeError(self.fail)
        return self.result


def _strings(value: Any) -> Iterator[str]:
    """Every string in parsed JSON or YAML, keys included."""
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for key, item in value.items():
            yield from _strings(key)
            yield from _strings(item)
    elif isinstance(value, list | tuple):
        for item in value:
            yield from _strings(item)


def _result_strings(value: Any) -> Iterator[str]:
    """Every string value in a tool result, with the tag names of ``tags``."""
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for key, item in value.items():
            if key == "tags":
                yield from item
            yield from _result_strings(item)
    elif isinstance(value, list | tuple):
        for item in value:
            yield from _result_strings(item)


@dataclass
class UcExecutor:
    """Runs the tool SQL on DuckDB over information schema rows built from the
    compiled layer, and serves the table docs of the foreign tables."""

    con: duckdb.DuckDBPyConnection
    docs: dict[str, list[list[Any]]]
    calls: list[str] = field(default_factory=list)

    def execute(self, sql: str, principal: Any, max_rows: int, timeout_s: int) -> Rows:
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
        kind, comment = ("FOREIGN", None) if foreign else ("MANAGED", t["comment"])
        rows["tables"].append((*parts, kind, comment))
        for i, (col, text) in enumerate(t["columns"].items(), 1):
            text = None if foreign else text
            rows["columns"].append((*parts, col, "STRING", text, "YES", i))
        if foreign:
            docs[tools.docs_sql(t["uc_name"])] = [
                [None, t["comment"]],
                *map(list, t["columns"].items()),
            ]
    for path in sorted((compiled / "metric_views").glob("*.yaml")):
        view = (*METRICS_SCHEMA.split("."), path.stem)
        text = path.read_text()
        rows["tables"].append((*view, "METRIC_VIEW", yaml.safe_load(text)["comment"]))
        rows["views"].append((*view, text))
    tags = [(n, CERTIFICATION_TAG, v) for n, v in meta["certification"].items()]
    tags += [(n, k, v) for n, kv in meta["policy_tags"].items() for k, v in kv.items()]
    tags += [
        (n, d["tag_key"], None)
        for d in meta["domains"]
        for n in d["tables"] + d["metric_views"]
    ]
    for name, key, value in tags:
        table = "table_tags" if name.count(".") == 2 else "column_tags"
        rows[table].append((*name.split("."), key, value))
    pks: dict[str, tuple[str, ...]] = {}
    sql = (compiled / "sql" / "20_constraints.sql").read_text()
    for table, name, kind, col, ref in CONSTRAINT.findall(sql):
        parts = table.split(".")
        rows["table_constraints"].append((*parts, name, kind))
        rows["key_column_usage"].append(
            (*parts[:2], name, *parts, col, 1, 1 if ref else None)
        )
        if ref:
            rows["referential_constraints"].append((*parts[:2], name, *pks[ref]))
        else:
            pks[table] = (*parts[:2], name)
    con = duckdb.connect()
    con.execute("CREATE SCHEMA uc")
    for table, cols in UC_SCHEMA.items():
        types = ", ".join(f"{c} {'INT' if 'position' in c else 'VARCHAR'}" for c in cols)
        con.execute(f"CREATE TABLE uc.{table} ({types})")
        marks = ", ".join("?" * len(cols))
        con.executemany(f"INSERT INTO uc.{table} VALUES ({marks})", rows[table])
    return UcExecutor(con, docs)


def _context(uc: UcExecutor, objects: list[str]) -> ToolResult:
    uc.calls.clear()
    out = tools.configure(uc).handlers()["uc_get_context"]({"objects": objects}, Ctx())
    tools._configured = None
    assert out.error is None, out.error
    return out


def _arm_d_tools(path: Path = ARMS) -> dict[str, str | None]:
    arms = yaml.safe_load(path.read_text())["arms"]["D"]["tools"]
    return {t["name"]: t.get("mirrors") for t in arms if t["name"] != "genie_ask"}


def test_tool_names_match_the_harness_arm_d_tools() -> None:
    base = _arm_d_tools()
    assert set(tools.TOOL_NAMES) == {*base, *TUNED_D_TOOLS}
    assert list(_arm_d_tools(TUNED_ARMS)) == [*base, "uc_get_context"]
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
    executor = FakeExecutor()
    handlers = tools.DatabricksTools(executor).handlers()
    handlers["uc_trace_supply_exposure"]({"supplier_id": "SUP-014"}, Ctx())
    assert executor.calls[0][0].endswith("trace_supply_exposure('SUP-014', NULL)")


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
    ("name", "tool_input"),
    [
        ("uc_shortest_bom_path", {"material_id": "RM-221"}),
        ("uc_get_reference", {"set_name": 3}),
        ("uc_check_policy", {"tables": "t", "role": "r", "purpose": "p"}),
        ("uc_trace_supply_exposure", {"supplier_id": "S", "extra": 1}),
        ("uc_describe", {"object": "core.account"}),
        ("uc_describe", {"object": "a.b.c; DROP TABLE x"}),
        ("uc_get_context", {"objects": []}),
        ("uc_get_context", {"objects": [ACCOUNT] * 9}),
        ("uc_get_context", {"objects": [ACCOUNT, "core.account"]}),
        ("uc_get_context", {"objects": ["a.b.c; DROP TABLE x"]}),
        ("uc_get_context", {"objects": ACCOUNT}),
        ("uc_get_context", {"objects": [1]}),
    ],
)
def test_bad_input_returns_an_error_without_sql(
    name: str, tool_input: dict[str, Any]
) -> None:
    executor = FakeExecutor()
    out = tools.DatabricksTools(executor).handlers()[name](tool_input, Ctx())
    assert out.error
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


def test_uc_describe_folds_facts() -> None:
    columns = ["section", "name", "data_type", "comment", "value"]
    rows: list[list[Any]] = [
        ["column", "acct_id", "string", "Account key", "NO"],
        ["column_tag", "acct_id.pii", None, None, "false"],
        ["constraint", "account_pk", "PRIMARY KEY", None, None],
        ["object", "account", "MANAGED", "Customer accounts", None],
        ["table_tag", "system.certification_status", None, None, "certified"],
    ]
    executor = FakeExecutor(Rows(columns, rows))
    out = tools.DatabricksTools(executor).uc_describe(
        {"object": "pharma_demo.core.account"}, Ctx()
    )
    result = out.result
    assert result["found"] is True
    assert result["comment"] == "Customer accounts"
    assert result["tags"] == {"system.certification_status": "certified"}
    assert result["columns"][0]["tags"] == {"pii": "false"}
    assert result["constraints"] == [{"name": "account_pk", "type": "PRIMARY KEY"}]
    assert "table_name = 'account'" in executor.calls[0][0]


def test_uc_describe_reports_a_missing_object() -> None:
    columns = ["section", "name", "data_type", "comment", "value"]
    executor = FakeExecutor(Rows(columns, []))
    out = tools.DatabricksTools(executor).uc_describe({"object": "a.b.c"}, Ctx())
    assert out.result["found"] is False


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
    objects = out.result["objects"]
    assert [o["object"] for o in objects] == [TERRITORY, BOM, ACCOUNT]
    meta = json.loads((compiled / "uc_metadata.json").read_text())
    comments = {t["uc_name"]: t["comment"] for t in meta["tables"]}
    assert [o["comment"] for o in objects] == [comments[o["object"]] for o in objects]
    assert objects[2]["constraints"] == [{"name": "account_pk", "type": "PRIMARY KEY"}]
    assert objects[2]["tags"][CERTIFICATION_TAG] == meta["certification"][ACCOUNT]


def test_uc_get_context_lists_fk_joins_between_the_objects(uc: UcExecutor) -> None:
    out = _context(uc, [PRESCRIBER, ACCOUNT, PRODUCT])
    assert out.result["joins"] == [f"{PRESCRIBER}.account_id = {ACCOUNT}.account_id"]
    assert _context(uc, [PRODUCT, ACCOUNT]).result["joins"] == []


def test_uc_get_context_lists_metric_views_of_the_object_domains(
    uc: UcExecutor, compiled: Path
) -> None:
    meta = json.loads((compiled / "uc_metadata.json").read_text())
    tagged = tools.configure(uc)
    tools._configured = None
    assert tagged.domain_tags == {d["tag_key"] for d in meta["domains"]}
    objects = [ACCOUNT, IC_ATTAINMENT]
    names = {
        v
        for d in meta["domains"]
        if {*d["tables"], *d["metric_views"]} & set(objects)
        for v in d["metric_views"]
    } - {IC_ATTAINMENT}
    days_of_supply = f"{METRICS_SCHEMA}.days_of_supply"
    assert meta["certification"][days_of_supply] == meta["certification"][ACCOUNT]
    assert days_of_supply not in names
    views = compiled / "metric_views"
    assert _context(uc, objects).result["metric_views"] == [
        {
            "name": n,
            "comment": yaml.safe_load((views / f"{n.rsplit('.', 1)[1]}.yaml").read_text())[
                "comment"
            ],
        }
        for n in sorted(names)
    ]


def test_uc_get_context_adds_no_knowledge(uc: UcExecutor, compiled: Path) -> None:
    meta = json.loads((compiled / "uc_metadata.json").read_text())
    views = [p.read_text() for p in (compiled / "metric_views").glob("*.yaml")]
    sql = (compiled / "sql" / "20_constraints.sql").read_text()
    assert CERTIFICATION_TAG in (compiled / "sql" / "30_certification.sql").read_text()
    known = {*_strings(meta), *views, CERTIFICATION_TAG}
    known |= {s for v in views for s in _strings(yaml.safe_load(v))}
    known |= {name for _, name, *_ in CONSTRAINT.findall(sql)}
    columns = {t["uc_name"]: set(t["columns"]) for t in meta["tables"]}
    objects = [PRESCRIBER, ACCOUNT, TERRITORY, BOM, IC_ATTAINMENT]
    result = _context(uc, objects).result
    assert result["joins"]
    for edge in result["joins"]:
        for side in edge.split(" = "):
            table, column = side.rsplit(".", 1)
            assert column in columns[table], edge
    rest = {k: v for k, v in result.items() if k != "joins"}
    allowed = known | set(objects) | FIXED_UC_VALUES
    assert set(_result_strings(rest)) - allowed == set()


def test_tuned_arm_d_adds_only_uc_get_context() -> None:
    base, tuned = (load_arms_config(p)[Arm.DATABRICKS] for p in (ARMS, TUNED_ARMS))
    extra = ArmToolConfig("uc_get_context", base.tools[1].impl)
    assert tuned == dataclasses.replace(base, tools=(*base.tools, extra))
    assert hashlib.sha256(ARMS.read_bytes()).hexdigest() == BASE_ARMS_SHA256
    prompt = system_prompt("databricks").encode()
    assert hashlib.sha256(prompt).hexdigest() == BASE_D_PROMPT_SHA256
    line = f"- uc_get_context: {ARM_D_FIXED_TOOL_SCHEMAS['uc_get_context'].description}"
    assert line in system_prompt("databricks", arms_config=TUNED_ARMS)


def test_uc_context_is_a_frozen_dataclass() -> None:
    fields = [f.name for f in dataclasses.fields(tools.UcContext)]
    assert fields == ["objects", "joins", "metric_views"]
    with pytest.raises(dataclasses.FrozenInstanceError):
        tools.UcContext((), (), ()).joins = ()  # type: ignore[misc]
