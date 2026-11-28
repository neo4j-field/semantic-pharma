"""Arm N supply traces, lead times and reference sets."""

from __future__ import annotations

import json
from typing import Any

import pytest

from pharma_semantic.neo4j import cypher
from pharma_semantic.neo4j.tools import (
    NeoTools,
    lead_time_stages,
)
from pharma_semantic.shared.tool_contract import ROW_LIMIT

from ..conftest import AS_OF, FakeGraph
from .conftest import (
    FINISHED_KEYS,
    LEAD_KEYS,
    LEAD_ROWS,
    PATH_1001,
    STAGE_KEYS,
    STARTING_KEYS,
    SUBSTITUTE_KEYS,
    TRACE_KEYS,
    ok,
    stage,
    trace_rows,
)


def test_trace_shape() -> None:
    graph = FakeGraph(trace_rows())
    result = ok(
        NeoTools(graph, as_of=AS_OF).trace_supply_exposure({"supplier_id": "S-104"})
    )
    assert set(result) == TRACE_KEYS
    assert set(result["starting_materials"][0]) == STARTING_KEYS
    assert all(set(f) == FINISHED_KEYS for f in result["finished_goods"])
    assert set(result["approved_substitute_check"][0]) == SUBSTITUTE_KEYS
    assert result["material_filter"] is None
    assert result["finished_good_count"] == 2
    assert result["ndc11_in_commercial_db"] == 1
    fg = result["finished_goods"][0]
    assert fg["ndc11"] == "70001010130"
    assert fg["product"] == "LACRIVIA 30"
    assert fg["example_path"] == PATH_1001
    sample = result["finished_goods"][1]
    assert sample["product"] == "Sample pack"
    assert sample["ndc11"] is None
    assert result["starting_materials"][0]["single_source"] is True
    assert result["expired_bom_edges_ignored_count"] == 1
    assert (
        result["approved_substitute_check"][0]["substitute_also_constrained"] is False
    )
    assert result["approved_substitute_check"][0]["rule"] == "BR-SUB-01"


def test_trace_passes_as_of_and_fg_type_as_parameters() -> None:
    graph = FakeGraph(trace_rows())
    NeoTools(graph, as_of=AS_OF).trace_supply_exposure(
        {"supplier_id": "S-104", "material_id": "RM-221"}
    )
    (trace,) = graph.called("supply_trace")
    assert trace == {"materials": ["RM-221"], "asOf": AS_OF, "finishedGoodType": "FG"}
    assert graph.called("supply_starting_materials")[0]["materialId"] == "RM-221"
    (expired,) = graph.called("supply_expired_edge_count")
    assert expired["asOf"] == AS_OF
    assert expired["materials"] == [
        "CMP-310", "FG-1001", "FG-9001", "FILL-501", "RM-221", "SEMI-031", "SEMI-044",
    ]  # fmt: skip


def test_trace_caps_each_list_and_sets_truncated() -> None:
    rows = trace_rows()
    one = rows["supply_trace"][0]
    rows["supply_trace"] = [
        dict(one, finished_good=f"FG-{i:04d}") for i in range(ROW_LIMIT + 5)
    ]
    out = NeoTools(FakeGraph(rows), as_of=AS_OF).trace_supply_exposure(
        {"supplier_id": "S-104"}
    )
    result = ok(out)
    assert len(result["finished_goods"]) == ROW_LIMIT
    assert result["finished_good_count"] == ROW_LIMIT + 5
    assert out.meta.truncated is True
    out = NeoTools(FakeGraph(trace_rows()), as_of=AS_OF).trace_supply_exposure(
        {"supplier_id": "S-104"}
    )
    assert out.meta.truncated is False


def test_trace_material_the_supplier_does_not_supply() -> None:
    rows = trace_rows() | {"supply_starting_materials": []}
    out = NeoTools(FakeGraph(rows), as_of=AS_OF).trace_supply_exposure(
        {"supplier_id": "S-104", "material_id": "RM-999"}
    )
    assert out.result is None
    assert out.error == "S-104 does not supply RM-999"


def test_trace_keeps_shallowest_path_per_finished_good() -> None:
    rows = trace_rows()
    deep = dict(rows["supply_trace"][0], depth=7, path=["RM-221", "X", "Y", "FG-1001"])
    rows["supply_trace"] = [deep, *rows["supply_trace"]]
    result = ok(NeoTools(FakeGraph(rows), as_of=AS_OF).trace_supply_exposure(
        {"supplier_id": "S-104"}
    ))  # fmt: skip
    fg = result["finished_goods"][0]
    assert fg["depth"] == 5
    assert fg["example_path"] == PATH_1001


def test_trace_unknown_supplier() -> None:
    out = NeoTools(FakeGraph(), as_of=AS_OF).trace_supply_exposure(
        {"supplier_id": "S-0"}
    )
    assert out.result is None
    assert out.error == "unknown supplier S-0"
    out = NeoTools(FakeGraph()).trace_supply_exposure({})
    assert out.error == "missing required input 'supplier_id'"
    assert out.to_dict()["result"] is None


def test_as_of_comes_from_the_layer() -> None:
    rows = trace_rows() | {"layer_as_of": [{"asOf": "2026-09-30"}]}
    graph = FakeGraph(rows)
    ok(NeoTools(graph).trace_supply_exposure({"supplier_id": "S-104"}))
    assert graph.called("supply_trace")[0]["asOf"] == AS_OF
    out = NeoTools(FakeGraph(trace_rows())).trace_supply_exposure(
        {"supplier_id": "S-104"}
    )
    assert "no Layer node" in str(out.error)


MATERIAL_TYPES = [
    {"material": "RM-221", "type": "RAW"},
    {"material": "CMP-310", "type": "COMPONENT"},
    {"material": "FG-1001", "type": "FG"},
    {"material": "FG-2001", "type": "FG"},
]


def material_types(params: dict[str, Any]) -> list[dict[str, Any]]:
    return [r for r in MATERIAL_TYPES if r["material"] in params["materialIds"]]


def test_lead_times_worked_example() -> None:
    graph = FakeGraph({"lead_time_stages": LEAD_ROWS, "material_types": material_types})
    result = ok(NeoTools(graph, as_of=AS_OF).get_lead_times(
        {"material_id": "RM-221", "finished_good": "FG-1001"}
    ))  # fmt: skip
    assert set(result) == LEAD_KEYS
    assert all(set(s) == STAGE_KEYS for s in result["stages"])
    assert [s["stage_days"] for s in result["stages"]] == [6, 10, 4, 8, 3, 19]
    assert [s["cumulative_days"] for s in result["stages"]] == [6, 16, 20, 28, 31, 50]
    assert result["total_days_from_arrival_to_dc"] == 50
    assert result["rule"] == "BR-LEAD-01"
    assert result["stages"][0]["source"] == "MES standard times: material override"
    assert result["stages"][4]["source"] == "MES standard times: FILL default"
    assert graph.called("lead_time_stages")[0]["asOf"] == AS_OF


def test_lead_time_stage_without_entry_counts_zero() -> None:
    (only,) = lead_time_stages([stage(0, "X-1", "RAW")])
    assert only["stage_days"] == 0
    assert only["source"] == "MES standard times: no entry"


def test_lead_times_without_path_is_an_error() -> None:
    graph = FakeGraph({"material_types": material_types})
    out = NeoTools(graph, as_of=AS_OF).get_lead_times(
        {"material_id": "RM-221", "finished_good": "FG-2001"}
    )
    assert out.error == "no current BOM path from RM-221 to FG-2001"


def test_lead_times_target_must_be_a_known_finished_good() -> None:
    graph = FakeGraph({"material_types": material_types})
    tools = NeoTools(graph, as_of=AS_OF)
    out = tools.get_lead_times({"material_id": "RM-221", "finished_good": "CMP-310"})
    assert out.error == "CMP-310 is not a finished good (type COMPONENT)"
    out = tools.get_lead_times({"material_id": "RM-999", "finished_good": "FG-1001"})
    assert out.error == "unknown material RM-999"
    out = tools.get_lead_times({"material_id": "RM-221", "finished_good": "FG-9"})
    assert out.error == "unknown material FG-9"
    assert graph.called("lead_time_stages") == []


REFERENCE_SETS = [
    {"name": "approved_substitutes", "kind": "imported"},
    {
        "name": "market_definition",
        "kind": "warehouse",
        "source": "pharma_demo.biz.mkt_def_driver",
        "key": ["brand"],
        "fields": ["brand", "market"],
        "columns": [
            "pharma_demo.core.product.brand_nm",
            "pharma_demo.biz.mkt_def_driver.mkt_def",
        ],
        "join": "driver.prod_ndc11 = product.prod_ndc11",
    },
]
SUBSTITUTE = {"brand": "LACRIVIA", "substitute": "CYCLOSPORINE OS", "condition": "c"}


@pytest.mark.parametrize(
    ("set_name", "result", "error", "row_reads"),
    [
        ("approved_substitutes", [SUBSTITUTE], None, 1),
        (
            "market_definition",
            {
                "source": "pharma_demo.biz.mkt_def_driver",
                "key": ["brand"],
                "fields": {
                    "brand": "pharma_demo.core.product.brand_nm",
                    "market": "pharma_demo.biz.mkt_def_driver.mkt_def",
                },
                "join": "driver.prod_ndc11 = product.prod_ndc11",
            },
            None,
            0,
        ),
        (
            "nope",
            None,
            "unknown reference set nope; known sets: "
            "approved_substitutes, market_definition",
            0,
        ),
    ],
)
def test_get_reference_by_set_kind(
    set_name: str, result: Any, error: str | None, row_reads: int
) -> None:
    """Imported sets return their rows; warehouse sets return the table to query."""
    graph = FakeGraph(
        {
            "reference_sets": REFERENCE_SETS,
            "reference_imported": [{"data": json.dumps(SUBSTITUTE), "ordinal": 0}],
        }
    )
    out = NeoTools(graph).get_reference({"set_name": set_name, "key": "LACRIVIA"})
    assert (out.result, out.error) == (result, error)
    assert out.meta.truncated is False
    reads = graph.called("reference_imported")
    assert (
        reads
        == [{"setName": set_name, "key": "LACRIVIA", "limit": ROW_LIMIT + 1}]
        * row_reads
    )
    assert [n for n, _ in graph.calls if n.startswith("reference_")] == [
        "reference_sets",
        *["reference_imported"] * row_reads,
    ]


def test_get_reference_truncates_at_row_limit() -> None:
    rows = [
        {"data": json.dumps({"brand": str(i)}), "ordinal": i}
        for i in range(ROW_LIMIT + 1)
    ]
    graph = FakeGraph({"reference_sets": REFERENCE_SETS, "reference_imported": rows})
    out = NeoTools(graph).get_reference({"set_name": "approved_substitutes"})
    assert len(ok(out)) == ROW_LIMIT
    assert out.meta.rows_returned == ROW_LIMIT
    assert out.meta.truncated is True
    assert out.to_dict()["meta"]["truncated"] is True
    assert graph.called("reference_imported")[0]["key"] is None

    graph = FakeGraph(
        {"reference_sets": REFERENCE_SETS, "reference_imported": rows[:-1]}
    )
    out = NeoTools(graph).get_reference({"set_name": "approved_substitutes"})
    assert out.meta.truncated is False


def test_get_reference_keys_match_without_case() -> None:
    """The key is passed as given; every keyed statement lower-cases both sides."""
    keyed = [
        "reference_imported",
        "reference_market_definition",
        "reference_reject_codes",
        "reference_channels",
        "reference_territories",
        "reference_ndc_crosswalk",
    ]
    for name in keyed:
        text = cypher.query(cypher.TOOLS_FILE, name)
        assert "toLower($key)" in text, name
    graph = FakeGraph({"reference_sets": REFERENCE_SETS})
    NeoTools(graph).get_reference(
        {"set_name": "approved_substitutes", "key": "lacrivia"}
    )
    assert graph.called("reference_imported")[0]["key"] == "lacrivia"
