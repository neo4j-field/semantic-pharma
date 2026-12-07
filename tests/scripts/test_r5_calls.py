"""arms-wire-2 rules 1 and 3 (arms.md rule 10, contract M2): r5_calls.py writes
the R5 equality calls from the shared metric specs and the certified query
inputs only, and writes no G call, since G has genie_ask only."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType

import jsonschema
import yaml

from pharma_semantic.shared.certified import CertifiedQuery
from pharma_semantic.shared.metric_specs import (
    MetricFormat,
    SharedDimension,
    SharedMetricSpec,
    load_metric_specs,
)
from pharma_semantic.shared.tool_contract import TOOL_PAIRS

_SCRIPT = Path(__file__).resolve().parents[2] / "scripts/b2/r5_calls.py"


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("b2_r5_calls", _SCRIPT)
    if spec is None or spec.loader is None:
        raise ImportError(_SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


r5 = _load()
QUARTER = "CONCAT(YEAR(d), 'Q', QUARTER(d))"


def _spec(name: str, status: str, dims: dict[str, str]) -> SharedMetricSpec:
    dimensions = tuple(SharedDimension(n, e, n) for n, e in dims.items())
    return SharedMetricSpec(
        name, "SELECT 1", dimensions, name, (), MetricFormat.COUNT, "COUNT(*)", status
    )


def _query(name: str, *inputs: str) -> CertifiedQuery:
    return CertifiedQuery(name, "", "SELECT 1", inputs, ())


SPECS = {
    "share": _spec("share", "ratified", {"brand": "brand_nm", "quarter": QUARTER}),
    "total": _spec("total", "ratified", {}),
    "draft": _spec("draft", "unratified", {"brand": "brand_nm"}),
}
CERTIFIED = [
    _query("shortest_bom_path", "material_id", "finished_good"),
    _query("trace_supply_exposure", "supplier_id", "material_id"),
]


def test_the_calls_on_fixture_specs(tmp_path: Path) -> None:
    out = tmp_path / "r5.yaml"
    r5.write(r5.r5_calls(SPECS, CERTIFIED), out)
    calls = yaml.safe_load(out.read_text())["calls"]
    got = [(c["pair"], c["n_tool"], c["d_tool"], c["input"]) for c in calls]
    p3 = ("P3", "query_metric", "uc_query_metric")
    assert got == [
        (*p3, {"metric": "share"}),
        (*p3, {"metric": "share", "dimensions": ["brand"]}),
        (*p3, {"metric": "share", "filters": [{"column": "quarter", **r5.FILTER}]}),
        (*p3, {"metric": "total"}),
        (
            "P5",
            "trace_supply_exposure",
            "uc_trace_supply_exposure",
            {"supplier_id": r5.VALUE, "material_id": r5.VALUE},
        ),
        (
            "P6",
            "shortest_bom_path",
            "uc_shortest_bom_path",
            {"material_id": r5.VALUE, "finished_good": r5.VALUE},
        ),
    ]
    assert len({c["id"] for c in calls}) == len(calls)
    for c in calls:
        schema = TOOL_PAIRS[c["pair"]].n.input_schema
        role = {"role": "SUPPLY_PLANNER"} if c["pair"] == "P3" else {}
        jsonschema.validate(c["input"] | role, schema)
    assert "genie_ask" not in out.read_text()


def test_a_raw_column_filter_is_the_fallback() -> None:
    raw = {"only": _spec("only", "ratified", {"brand": "brand_nm"})}
    [_, _, filtered] = r5.r5_calls(raw, CERTIFIED)[:3]
    assert filtered.input["filters"][0]["column"] == "brand"


def test_main_writes_the_real_calls(tmp_path: Path) -> None:
    """Offline over the repository's specs: 3 P3 calls per ratified metric and one
    each for P5 and P6, with at least one filter on a dimension that is not a raw
    column [seq, revision 3.4 check; review N3]."""
    out = tmp_path / "r5.yaml"
    assert r5.main([str(out)]) == 0
    calls = yaml.safe_load(out.read_text())["calls"]
    pairs = [c["pair"] for c in calls]
    assert (pairs.count("P5"), pairs.count("P6")) == (1, 1)
    assert set(pairs) == {"P3", "P5", "P6"}
    specs = load_metric_specs("2031-01-15")
    ratified = [n for n, s in specs.items() if s.status == "ratified"]
    p3 = sorted(c["input"]["metric"] for c in calls if c["pair"] == "P3")
    assert ratified and p3 == sorted(ratified * 3)
    exprs = [
        {d.name: d.expr for d in specs[c["input"]["metric"]].dimensions}[f["column"]]
        for c in calls
        for f in c["input"].get("filters", [])
    ]
    assert exprs
    assert any(not r5.is_column(e) for e in exprs)
