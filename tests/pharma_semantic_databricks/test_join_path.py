"""P4, ``uc_join_path``: the contract's join path rule over D's compiled layer.

The rule is in ``docs/b3/tool-contract.md``, "P4, the join path rule [S3]". The
handler reads the approved paths from the compiled ``join_paths`` function, which
runs here in DuckDB.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import duckdb
import pytest
import sqlglot

from pharma_semantic.databricks import tools
from pharma_semantic.databricks.common import JOIN_PATHS_FUNCTION
from pharma_semantic.databricks.context import BuildContext
from pharma_semantic.databricks.tools import ApprovedPath, NoJoinPathError
from pharma_semantic.shared.tool_contract import Platform, ToolResult

from .test_tools import Ctx, FakeError, FakeExecutor, Rows

CLAIM = "Claim to ClaimRejection group"
EXPOSURE = "PackagedProduct to customers and payers"
MATERIAL_PACK = "Material to PackagedProduct (cross-platform)"
SHARE = "Prescription to TherapeuticMarket"
SUPPLIER = "Supplier to finished goods (multi-level BOM)"
REP = "SalesRep to Prescriber"


@dataclass
class DuckExecutor:
    """Runs the compiled ``join_paths`` body in DuckDB."""

    body: str
    calls: list[str] = field(default_factory=list)

    def execute(
        self, sql: str, principal: object, max_rows: int, timeout_s: int
    ) -> Rows:
        self.calls.append(sql)
        inlined = sql.replace(f"{JOIN_PATHS_FUNCTION}()", f"({self.body})")
        [duck] = sqlglot.transpile(inlined, read="databricks", write="duckdb")
        cur = duckdb.connect().execute(duck)
        rows = [list(r) for r in cur.fetchall()]
        return Rows([d[0] for d in cur.description], rows[:max_rows])


@pytest.fixture(scope="module")
def body(compiled: Path) -> str:
    sql = (compiled / "sql" / "60_functions.sql").read_text(encoding="utf-8")
    head = f"CREATE OR REPLACE FUNCTION {JOIN_PATHS_FUNCTION}("
    [create] = [s for s in sql.split(";\n") if head in s]
    return create.split("\nRETURN\n", 1)[1].rstrip().rstrip(";")


def _call(body: str, tool_input: dict[str, Any]) -> ToolResult:
    executor = DuckExecutor(body)
    out = tools.DatabricksTools(executor, (FakeError,)).uc_join_path(tool_input, Ctx())
    assert out.meta.platform == Platform.DATABRICKS
    assert len(executor.calls) == 1
    return out


def test_the_compiled_function_holds_every_approved_step(
    body: str, ctx: BuildContext
) -> None:
    executor = DuckExecutor(body)
    out = executor.execute(tools.join_paths_sql(), None, 200, 10)
    assert out.columns == [
        "path", "from_concept", "to_concept", "transform", "ordinal", "step"
    ]  # fmt: skip
    assert out.rows == [
        [p.name, p.from_concept, p.to_concept, p.transform, i, step]
        for p in sorted(ctx.kb.join_paths, key=lambda p: p.name)
        for i, step in enumerate(p.steps, 1)
    ]


@pytest.mark.parametrize(
    ("ends", "match", "names"),
    [
        (("Claim", "ClaimRejection"), "direct", [CLAIM]),
        (("ClaimRejection", "claim"), "direct", [CLAIM]),
        (("pharma_demo.raw_3p.rxt_wkly", "Account"), "direct", [EXPOSURE]),
        (("supply_demo.dbo.material", "SUPPLY_DEMO.dbo.BOM"), "direct", [SUPPLIER]),
        (("Supplier", "PackagedProduct"), "chain", [SUPPLIER, MATERIAL_PACK]),
        (("SalesRep", "TherapeuticMarket"), "chain", [REP, EXPOSURE, SHARE]),
    ],
    ids=["direct", "reversed", "table", "fabric-table", "chain-2", "chain-3"],
)
def test_join_path_follows_the_rule_over_the_compiled_layer(
    body: str,
    ctx: BuildContext,
    ends: tuple[str, str],
    match: str,
    names: list[str],
) -> None:
    out = _call(body, {"from": ends[0], "to": ends[1]})
    assert out.error is None, out.error
    paths = {p.name: p for p in ctx.kb.join_paths}
    assert out.result == {
        "match": match,
        "paths": [
            {
                "name": n,
                "steps": list(paths[n].steps),
                "transform": paths[n].transform,
            }
            for n in names
        ],
    }


def test_no_approved_path_is_an_error(body: str) -> None:
    out = _call(body, {"from": "Claim", "to": "Supplier"})
    assert (out.result, out.error) == (None, "no approved join path")


def _path(name: str, ends: tuple[str, str], *tables: str) -> ApprovedPath:
    return ApprovedPath(name, *ends, None, tuple(f"c.s.{t}.id" for t in tables))


def test_a_tie_takes_the_smallest_tuple_of_path_names() -> None:
    paths = [
        _path("z start", ("A", "M"), "t1", "t2"),
        _path("b start", ("A", "M"), "t1", "t3"),
        _path("y end", ("N", "B"), "t2", "t9"),
        _path("c end", ("N", "B"), "t3", "t9"),
        _path("a end", ("N", "B"), "t2", "t8"),
    ]
    match, chosen = tools.choose_paths(paths, "A", "B")
    assert (match, [p.name for p in chosen]) == ("chain", ["b start", "c end"])


def test_direct_paths_win_over_chains_and_sort_by_name() -> None:
    paths = [
        _path("z", ("B", "A"), "t1"),
        _path("m", ("A", "X"), "t1"),
        _path("n", ("X", "B"), "t1"),
        _path("a", ("A", "B"), "t2"),
    ]
    match, chosen = tools.choose_paths(paths, "A", "B")
    assert (match, [p.name for p in chosen]) == ("direct", ["a", "z"])


def test_a_chain_never_passes_three_paths() -> None:
    paths = [
        _path("p1", ("A", "X"), "t1", "t2"),
        _path("p2", ("X", "Y"), "t2", "t3"),
        _path("p3", ("Y", "Z"), "t3", "t4"),
        _path("p4", ("Z", "B"), "t4", "t5"),
    ]
    with pytest.raises(NoJoinPathError, match="no approved join path"):
        tools.choose_paths(paths, "A", "B")
    assert len(tools.choose_paths(paths[1:], "X", "B")[1]) == 3


def test_a_concept_matches_only_its_own_end_and_a_table_both() -> None:
    paths = [_path("p", ("A", "B"), "t1")]
    with pytest.raises(NoJoinPathError):
        tools.choose_paths(paths, "A", "A")
    assert tools.choose_paths(paths, "c.s.t1", "A")[0] == "direct"


@pytest.mark.parametrize(
    ("tool_input", "error"),
    [
        ({"from": "Claim"}, "to is required"),
        ({"from": "Claim", "to": 3}, "to must be a string"),
        ({"from": "Claim", "to": "x", "via": "y"}, "unknown input fields: via"),
    ],
)
def test_bad_input_is_an_error_and_runs_no_sql(
    tool_input: dict[str, Any], error: str
) -> None:
    executor = FakeExecutor()
    out = tools.DatabricksTools(executor, (FakeError,)).uc_join_path(tool_input, Ctx())
    assert (out.result, out.error, executor.calls) == (None, error, [])


def test_a_failed_or_truncated_read_is_an_error() -> None:
    failed = FakeExecutor(fail="warehouse down")
    out = tools.DatabricksTools(failed, (FakeError,)).uc_join_path(
        {"from": "Claim", "to": "ClaimRejection"}, Ctx()
    )
    assert (out.result, out.error) == (None, "warehouse down")
    assert out.meta.sql[0].error == "warehouse down"
    cut = FakeExecutor(Rows(["path"], [], truncated=True))
    out = tools.DatabricksTools(cut, (FakeError,)).uc_join_path(
        {"from": "Claim", "to": "ClaimRejection"}, Ctx()
    )
    assert out.error == "the approved join paths were truncated"
