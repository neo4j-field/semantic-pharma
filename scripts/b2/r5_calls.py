"""Write the R5 equality calls, arms.md rule 10 [contract M2].

Usage: uv run python scripts/b2/r5_calls.py <out.yaml> < /dev/null

It reads the shared metric specs and the certified query inputs only, and runs
nothing live. For each ratified metric it writes one P3 call with no
dimension, one with the first declared dimension and one with one declared
filter. The filter's column is the first dimension whose expression is not a
raw column, such as a quarter, else the first dimension [seq, revision 3.4
check]. It writes one call each for P5 and P6, with every certified input.

The generator knows no data values, so each P5 and P6 input and each filter
value is the empty string, and a filter is ``!= ''``. R5 counts equal as the
same rows or the same refusal on both sides [contract 3.3]. P3's required
``role`` is left out: R5 runs each call under each principal and adds the
principal's role. No call is written for G, which has genie_ask only, by the
user's ruling of 2026-12-06.
"""

from __future__ import annotations

import argparse
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import sqlglot
import yaml
from sqlglot import exp

from pharma_semantic.shared.certified import CertifiedQuery, load_certified
from pharma_semantic.shared.metric_specs import SharedMetricSpec, load_metric_specs
from pharma_semantic.shared.tool_contract import TOOL_PAIRS

VALUE = ""
FILTER: dict[str, str] = {"op": "!=", "value": VALUE}
CERTIFIED_PAIRS = ("P5", "P6")


@dataclass(frozen=True)
class R5Call:
    id: str
    pair: str
    d_tool: str
    n_tool: str
    input: dict[str, Any]


def _call(call_id: str, pair: str, tool_input: dict[str, Any]) -> R5Call:
    tools = TOOL_PAIRS[pair]
    return R5Call(call_id, pair, tools.d_tool, tools.n_tool, tool_input)


def is_column(expr: str) -> bool:
    """Whether a dimension's expression is a bare column."""
    return isinstance(sqlglot.parse_one(expr, read="databricks"), exp.Column)


def metric_calls(spec: SharedMetricSpec) -> list[R5Call]:
    name = spec.name
    calls = [_call(f"P3 {name}", "P3", {"metric": name})]
    if not spec.dimensions:
        return calls
    first = spec.dimensions[0].name
    by = {"metric": name, "dimensions": [first]}
    column = next((d.name for d in spec.dimensions if not is_column(d.expr)), first)
    where = {"metric": name, "filters": [{"column": column, **FILTER}]}
    calls.append(_call(f"P3 {name} by {first}", "P3", by))
    calls.append(_call(f"P3 {name} where {column}", "P3", where))
    return calls


def r5_calls(
    specs: Mapping[str, SharedMetricSpec], certified: Sequence[CertifiedQuery]
) -> list[R5Call]:
    calls = [
        c for s in specs.values() if s.status == "ratified" for c in metric_calls(s)
    ]
    queries = {q.name: q for q in certified}
    for pair in CERTIFIED_PAIRS:
        query = queries[TOOL_PAIRS[pair].n_tool]
        calls.append(
            _call(f"{pair} {query.name}", pair, dict.fromkeys(query.inputs, VALUE))
        )
    return calls


def write(calls: Sequence[R5Call], out: Path) -> None:
    text = yaml.safe_dump({"calls": [asdict(c) for c in calls]}, sort_keys=False)
    out.write_text(text, encoding="utf-8")


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("out", type=Path, help="the YAML file to write")
    args = parser.parse_args(argv)
    # The calls read only names and dimensions, which no as-of date changes.
    specs = load_metric_specs(datetime.now(UTC).date().isoformat())
    calls = r5_calls(specs, load_certified())
    write(calls, args.out)
    print(f"{len(calls)} R5 calls written to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
