"""Contract pairs P1 to P7: arms D and N give equal answers on the same inputs.

Each test runs both sides through the seam in sides.py and checks its pair's
"equal when" rule from docs/b3/tool-contract.md. P8 keeps today's test,
tests/pharma_semantic_databricks/test_purpose_agreement.py. The tests fail until
lanes B and C build their sides and lane E wires the seam.
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any

import pytest

from pharma_semantic.shared.tool_contract import REFERENCE_SETS, to_n_terms

from .sides import D_SIDE, N_SIDE, WAITS, JoinAnswer, MetricFilter, shared_metrics

pending = pytest.mark.xfail(strict=True, reason=WAITS, raises=NotImplementedError)

ROOT = Path(__file__).resolve().parents[3]
CERTIFIED = ROOT / "semantic/shared/certified"

# Written from domain.yaml's concepts and org.yaml's roles, one per area.
CONTEXT_CALLS = [
    ("Which payers rejected the most claims, by rejection group?", "MARKET_ACCESS", ()),
    ("Which finished goods are exposed if one supplier stops?", "SUPPLY_PLANNER", ()),
    ("How did share move by territory?", "FIELD_SALES", ("TherapeuticMarket",)),
    ("Days of supply at each DC", "SUPPLY_PLANNER", ("DistributionCenter",)),
]


def _path(
    name: str, ends: tuple[str, str], tables: str, transform: str = ""
) -> dict[str, Any]:
    """A join_paths.yaml entry whose steps read the fixture tables t<n>."""
    steps = [f"pharma_demo.fx.t{n}.k" for n in tables.split()]
    entry: dict[str, Any] = {
        "name": name,
        "from_concept": ends[0],
        "to_concept": ends[1],
    }
    entry |= {"platforms": ["databricks"], "description": name, "steps": steps}
    return entry | ({"transform": transform} if transform else {})


# Each group of paths shares tables only within itself, so each case below has
# one answer under the contract's P4 rule.
JOIN_PATHS = [
    _path("Payer to Plan one", ("Payer", "Plan"), "1 2", "trim plan ids"),
    _path("Payer to Plan two", ("Plan", "Payer"), "1 3"),
    _path("Prescriber to Channel", ("Prescriber", "Channel"), "4 5"),
    _path("Claim to Formulary", ("Claim", "Formulary"), "5 6"),
    _path("Territory to District", ("Territory", "District"), "7 8"),
    _path("SalesRep to Call", ("SalesRep", "Call"), "8 9"),
    _path("Plant to Shipment", ("Plant", "Shipment"), "9 10"),
    _path("Material to BillOfMaterials", ("Material", "BillOfMaterials"), "11 12"),
    _path("Material to PurchaseOrder", ("Material", "PurchaseOrder"), "11 13"),
    _path(
        "DistributionCenter to Wholesaler",
        ("DistributionCenter", "Wholesaler"),
        "12 13 14",
    ),
]
JOIN_CASES = {
    "direct": ("Payer", "Plan", ("Payer to Plan one", "Payer to Plan two")),
    "direct, reversed": ("Plan", "Payer", ("Payer to Plan one", "Payer to Plan two")),
    "chain of 2": (
        "Prescriber",
        "Formulary",
        ("Prescriber to Channel", "Claim to Formulary"),
    ),
    "chain of 2 from a table": (
        "pharma_demo.fx.t4",
        "Formulary",
        ("Prescriber to Channel", "Claim to Formulary"),
    ),
    "chain of 3": (
        "Territory",
        "Shipment",
        ("Territory to District", "SalesRep to Call", "Plant to Shipment"),
    ),
    "tie": (
        "Material",
        "Wholesaler",
        ("Material to BillOfMaterials", "DistributionCenter to Wholesaler"),
    ),
    "no path": ("Payer", "Shipment", ()),
}


def _n_terms(value: object) -> object:
    """A D side output with every string, keys included, in N's terms."""
    if isinstance(value, str):
        return to_n_terms(value)
    if isinstance(value, Mapping):
        return {_n_terms(k): _n_terms(v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [_n_terms(v) for v in value]
    return value


def _one_line(sql: str) -> str:
    return " ".join(sql.split())


def test_the_term_map_swaps_each_d_term_for_n_terms() -> None:
    text = "uc_describe_object reads a Unity Catalog object, metric views and a "
    text += "Unity Catalog function."
    expected = "describe_object reads a knowledge graph node, metrics and a "
    expected += "certified query."
    assert to_n_terms(text) == expected


@pending
@pytest.mark.parametrize(("question", "role", "focus"), CONTEXT_CALLS)
def test_p1_context_gives_equal_knowledge_keys(
    question: str, role: str, focus: tuple[str, ...]
) -> None:
    d_keys = D_SIDE.context_keys(question, role, focus)
    assert d_keys
    assert d_keys == N_SIDE.context_keys(question, role, focus)


@pending
def test_p2_describe_object_is_equal_after_the_term_map() -> None:
    names = ["pharma_demo.core.product", *(m.name for m in shared_metrics())]
    names += [path.stem for path in sorted(CERTIFIED.glob("*.sql"))]
    for name in names:
        d_out = D_SIDE.describe_object(name)
        assert d_out, name
        assert _n_terms(d_out) == _n_terms(N_SIDE.describe_object(name)), name


@pending
def test_p3_both_sides_compile_from_the_same_shared_spec() -> None:
    metrics = shared_metrics()
    assert metrics
    for m in metrics:
        calls: list[tuple[tuple[str, ...], tuple[MetricFilter, ...]]] = [((), ())]
        calls += [((m.dimensions[0],), ())] if m.dimensions else []
        calls += (
            [((), (MetricFilter(m.filter_columns[0], "=", "x"),))]
            if m.filter_columns
            else []
        )
        for dims, filters in calls:
            d_query = D_SIDE.metric_query(m.name, dims, filters)
            assert d_query == N_SIDE.metric_query(m.name, dims, filters), m.name
            assert not isinstance(d_query, str), d_query
            spec = (d_query.source_table, d_query.expression)
            assert spec == (m.source_table, m.expression), m.name
            assert (d_query.dimensions, d_query.filters) == (dims, filters), m.name
        bad = (("not_a_declared_column",), ())
        d_error = D_SIDE.metric_query(m.name, *bad)
        assert isinstance(d_error, str), m.name
        assert d_error == N_SIDE.metric_query(m.name, *bad), m.name


@pending
@pytest.mark.parametrize(
    ("start", "end", "chosen"), JOIN_CASES.values(), ids=JOIN_CASES
)
def test_p4_join_path_follows_the_contract_rule(
    start: str, end: str, chosen: tuple[str, ...]
) -> None:
    by_name = {p["name"]: p for p in JOIN_PATHS}
    if chosen:
        steps = tuple(tuple(by_name[n]["steps"]) for n in chosen)
        transforms = tuple(by_name[n].get("transform") for n in chosen)
        expected = JoinAnswer(chosen, steps, transforms)
    else:
        expected = JoinAnswer((), (), (), "no approved join path")
    assert D_SIDE.join_path(JOIN_PATHS, start, end) == expected
    assert N_SIDE.join_path(JOIN_PATHS, start, end) == expected


@pending
@pytest.mark.parametrize("name", ["trace_supply_exposure", "shortest_bom_path"])
def test_p5_p6_both_sides_hold_the_shared_sql(name: str) -> None:
    shared = _one_line((CERTIFIED / f"{name}.sql").read_text())
    assert _one_line(D_SIDE.certified_sql(name)) == shared
    assert _one_line(N_SIDE.certified_sql(name)) == shared


@pending
@pytest.mark.parametrize("set_name", REFERENCE_SETS)
def test_p7_reference_rows_are_equal(set_name: str) -> None:
    d_out = D_SIDE.reference(set_name, None)
    assert d_out.get("error") is None and d_out.get("result"), set_name
    assert d_out == N_SIDE.reference(set_name, None)
    missing = D_SIDE.reference(set_name, "NO-SUCH-KEY")
    assert missing == N_SIDE.reference(set_name, "NO-SUCH-KEY")
