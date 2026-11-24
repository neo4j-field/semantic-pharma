"""Assemble finished goods and lead-time stages from Neo4j rows."""

from __future__ import annotations

from datetime import date
from typing import Any

from pharma_semantic.neo4j.graph import Row
from pharma_semantic.neo4j.supply import strip_ndc

MES = "MES standard times"


def _iso(value: Any) -> str | None:
    if value is None:
        return None
    if hasattr(value, "iso_format"):
        return str(value.iso_format())
    if isinstance(value, date):
        return value.isoformat()
    return str(value)


def _finished_goods(paths: list[Row]) -> list[dict[str, Any]]:
    """One entry per finished good: its shallowest path, ties broken by path ids."""
    best: dict[str, Row] = {}
    for p in sorted(paths, key=lambda p: (p["depth"], p["path"])):
        best.setdefault(p["finished_good"], p)
    out = []
    for fg in sorted(best):
        p = best[fg]
        packs = p["packs"]
        out.append(
            {
                "finished_good": fg,
                "product": packs[0]["pack"] if packs else p["name"],
                "ndc_dashed": p["ndc_dashed"],
                "ndc11": strip_ndc(p["ndc_dashed"]),
                "in_commercial_db": bool(packs),
                "via_material": p["via_material"],
                "depth": p["depth"],
                "example_path": p["path"],
                "_brands": [pk["brand"] for pk in packs if pk.get("brand")],
            }
        )
    return out


def lead_time_stages(rows: list[Row]) -> list[dict[str, Any]]:
    """Stage days per material. A material override replaces the type default,
    and a missing day count is zero."""
    stages = []
    cumulative = 0
    for r in sorted(rows, key=lambda r: r["position"]):
        override, default = r["override"], r["type_default"]
        times = override or default or {}
        if override:
            source = f"{MES}: material override"
        elif default:
            source = f"{MES}: {r['type']} default"
        else:
            source = f"{MES}: no entry"
        transit = times.get("transitDays") or 0
        make = times.get("makeDays") or 0
        qc = times.get("qcDays") or 0
        stage = transit + make + qc
        cumulative += stage
        stages.append(
            {
                "material": r["material"],
                "name": r["name"],
                "type": r["type"],
                "transit_days": transit,
                "make_days": make,
                "qc_days": qc,
                "note": times.get("note"),
                "source": source,
                "stage_days": stage,
                "cumulative_days": cumulative,
            }
        )
    return stages
