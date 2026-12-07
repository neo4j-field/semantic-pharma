"""Write the R5 equality calls, arms.md rule 10 [contract M2].

Usage:
  uv run python scripts/b2/r5_calls.py values runs-local/r5-values.yaml < /dev/null
  uv run python scripts/b2/r5_calls.py calls runs-local/r5-values.yaml <out.yaml> \
      < /dev/null

``values`` builds the seed-42 data set in a temporary folder, never data/, and
picks each value by one fixed offline rule [r5-inputs rule 1, seq M1]. A P3
filter's value is the first non-null value, in sort order, of its dimension
over the metric's own source rows after its WHERE; a DATE_TRUNC month is its
ISO date, the as-of date format. P5 is the first supplier_material pair, in
sort order, whose certified query returns rows. P6 is the first non-FG
material and FG material, in sort order, whose path query returns rows. The
file records the data's manifest hash, which K's reference index pins [seq E1];
the driver records the file's sha256 in pre-registration 3 [seq E2]. No arm
reads the file.

``calls`` reads the shared metric specs, the certified query inputs and the
values file, and runs nothing live. For each ratified metric it writes one P3
call with no dimension, one with the first declared dimension and one with one
``=`` filter. The filter's column is the first dimension whose expression is
not a raw column, such as a month, else the first dimension [seq, revision 3.4
check]. It writes one call each for P5 and P6, with every certified input.
R5 counts equal as the same rows or the same refusal on both sides [contract
3.3]. P3's required ``role`` is left out: R5 runs each call under each
principal and adds the principal's role. No call is written for G, which has
genie_ask only, by the user's ruling of 2026-12-06.
"""

from __future__ import annotations

import argparse
import json
import tempfile
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import asdict, dataclass
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import duckdb
import sqlglot
import yaml
from pydantic import BaseModel, ConfigDict, Field
from sqlglot import exp

from pharma_data.generate import generate
from pharma_semantic.shared.certified import CertifiedQuery, load_certified
from pharma_semantic.shared.manifest import load_manifest
from pharma_semantic.shared.metric_specs import SharedMetricSpec, load_metric_specs
from pharma_semantic.shared.tool_contract import TOOL_PAIRS

SEED = 42
CERTIFIED_PAIRS = ("P5", "P6")
Value = str | int | float


class R5Values(BaseModel):
    """The values file: each P3 filter value by metric and column, and each
    certified call's inputs by pair."""

    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)
    manifest_hash: str = Field(pattern="^[0-9a-f]{64}$")
    filters: dict[str, dict[str, Value]]
    certified: dict[str, dict[str, str]]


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


def filter_column(spec: SharedMetricSpec) -> str:
    first = spec.dimensions[0].name
    return next((d.name for d in spec.dimensions if not is_column(d.expr)), first)


def seeded(data_dir: Path) -> duckdb.DuckDBPyConnection:
    """The data set in DuckDB, each table a view under its lower-cased manifest
    and federated names."""
    con = duckdb.connect()
    for t in load_manifest(data_dir / "manifest.json").tables:
        cols = ", ".join(f"CAST({c.name} AS {c.type}) AS {c.name}" for c in t.columns)
        for name in sorted({n.lower() for n in (t.fq_name, t.federated_name) if n}):
            db, schema, _ = name.split(".")
            con.execute(f"ATTACH IF NOT EXISTS ':memory:' AS {db}")
            con.execute(f"CREATE SCHEMA IF NOT EXISTS {db}.{schema}")
            source = f"read_parquet('{data_dir / t.path}')"
            con.execute(f"CREATE VIEW {name} AS SELECT {cols} FROM {source}")
    return con


def _rows(con: duckdb.DuckDBPyConnection, sql: str, **params: object) -> list[Any]:
    [duck] = sqlglot.transpile(sql, read="databricks", write="duckdb")
    return con.execute(duck, params).fetchall()


def _value(v: object) -> Value:
    """A DuckDB value as file text: a timestamp or date is its ISO date."""
    if isinstance(v, datetime):
        return v.date().isoformat()
    if isinstance(v, date):
        return v.isoformat()
    if isinstance(v, str | int | float):
        return v
    raise TypeError(f"no file form for {type(v).__name__}")


def filter_value(con: duckdb.DuckDBPyConnection, spec: SharedMetricSpec) -> Value:
    """The first non-null value of the filter column over the metric's rows."""
    expr = {d.name: d.expr for d in spec.dimensions}[filter_column(spec)]
    where = f" WHERE {spec.filter}" if spec.filter else ""
    sql = f"SELECT DISTINCT {expr} AS v FROM (\n{spec.source}\n) AS src{where}"
    [duck] = sqlglot.transpile(sql, read="databricks", write="duckdb")
    first = f"SELECT v FROM ({duck}) WHERE v IS NOT NULL ORDER BY v LIMIT 1"
    [(v,)] = con.execute(first).fetchall()
    return _value(v)


def _first(con: duckdb.DuckDBPyConnection, sql: str) -> Iterator[str]:
    yield from (r[0] for r in con.execute(f"{sql} ORDER BY 1").fetchall())


def certified_values(
    con: duckdb.DuckDBPyConnection, queries: Mapping[str, CertifiedQuery]
) -> dict[str, dict[str, str]]:
    """P5 and P6 inputs whose certified query returns rows. None found raises."""
    material = "SELECT material_id FROM supply_demo.dbo.material WHERE material_typ"
    links = "SELECT supplier_id, material_id FROM supply_demo.dbo.supplier_material"
    p5 = con.execute(f"{links} ORDER BY 1, 2").fetchall()
    fgs = list(_first(con, f"{material} = 'FG'"))
    p6 = ((m, f) for m in _first(con, f"{material} <> 'FG'") for f in fgs)
    out: dict[str, dict[str, str]] = {}
    for pair, pairs in (("P5", iter(p5)), ("P6", p6)):
        query = queries[TOOL_PAIRS[pair].n_tool]
        given = (dict(zip(query.inputs, p, strict=True)) for p in pairs)
        out[pair] = next(g for g in given if _rows(con, query.text, **g))
    return out


def pick_values(data_dir: Path) -> R5Values:
    """Rule 1 on one generated data set."""
    manifest = load_manifest(data_dir / "manifest.json")
    con = seeded(data_dir)
    specs = load_metric_specs(manifest.as_of)
    filters = {
        s.name: {filter_column(s): filter_value(con, s)}
        for s in specs.values()
        if s.status == "ratified" and s.dimensions
    }
    queries = {q.name: q for q in load_certified()}
    raw = json.loads((data_dir / "manifest.json").read_text(encoding="utf-8"))
    certified = certified_values(con, queries)
    return R5Values(
        manifest_hash=raw["manifest_hash"], filters=filters, certified=certified
    )


def write_values(values: R5Values, out: Path) -> None:
    out.write_text(yaml.safe_dump(values.model_dump(), sort_keys=True), "utf-8")


def read_values(path: Path) -> R5Values:
    """The values file. A missing or malformed file raises."""
    return R5Values.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))


def metric_calls(spec: SharedMetricSpec, values: R5Values) -> list[R5Call]:
    name = spec.name
    calls = [_call(f"P3 {name}", "P3", {"metric": name})]
    if not spec.dimensions:
        return calls
    first = spec.dimensions[0].name
    by = {"metric": name, "dimensions": [first]}
    column = filter_column(spec)
    value = values.filters[name][column]
    where = {"metric": name, "filters": [{"column": column, "op": "=", "value": value}]}
    calls.append(_call(f"P3 {name} by {first}", "P3", by))
    calls.append(_call(f"P3 {name} where {column}", "P3", where))
    return calls


def r5_calls(
    specs: Mapping[str, SharedMetricSpec],
    certified: Sequence[CertifiedQuery],
    values: R5Values,
) -> list[R5Call]:
    calls = [
        c
        for s in specs.values()
        if s.status == "ratified"
        for c in metric_calls(s, values)
    ]
    queries = {q.name: q for q in certified}
    for pair in CERTIFIED_PAIRS:
        query = queries[TOOL_PAIRS[pair].n_tool]
        given = {k: values.certified[pair][k] for k in query.inputs}
        calls.append(_call(f"{pair} {query.name}", pair, given))
    return calls


def write(calls: Sequence[R5Call], out: Path) -> None:
    text = yaml.safe_dump({"calls": [asdict(c) for c in calls]}, sort_keys=False)
    out.write_text(text, encoding="utf-8")


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="step", required=True)
    sub.add_parser("values").add_argument("out", type=Path)
    calls_step = sub.add_parser("calls")
    calls_step.add_argument("values", type=Path)
    calls_step.add_argument("out", type=Path)
    args = parser.parse_args(argv)
    if args.step == "values":
        with tempfile.TemporaryDirectory() as tmp:
            generate(SEED, Path(tmp))
            write_values(pick_values(Path(tmp)), args.out)
        print(f"R5 values written to {args.out}")
        return 0
    values = read_values(args.values)
    # The calls read only names and dimensions, which no as-of date changes.
    specs = load_metric_specs(datetime.now(UTC).date().isoformat())
    calls = r5_calls(specs, load_certified(), values)
    write(calls, args.out)
    print(f"{len(calls)} R5 calls written to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
