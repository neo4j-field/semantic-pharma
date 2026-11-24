"""Supply network load: a graph copy of the Fabric supply tables, plus the
commercial reference tables from Databricks that the tools join to.

BOM rows become edges from child to parent. A row whose ``EFF_TO`` falls before
the layer's as-of date becomes ``WAS_COMPONENT_OF``. Every other row becomes
``COMPONENT_OF`` with its validity dates, so the tools can still filter on them.
Both keep ``effFrom`` in their identity, because a pair can repeat over time.

Supplier qualification is the global ``QUALIFIED_FLG`` on SUPPLIER_MATERIAL.
The warehouse has no per-plant qualification. The schema doc places plant-level
approval in the supplier portal, outside both warehouses, so it is not loaded.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from pharma_semantic.neo4j.model import LoadPlan
from pharma_semantic.neo4j.sources import SourceRow, TableSource
from pharma_semantic.shared.manifest import DATABRICKS_PREFIX, FABRIC_NAMESPACE

FABRIC = FABRIC_NAMESPACE
DBX = DATABRICKS_PREFIX

SUPPLY_TABLES = {
    "material": f"{FABRIC}.MATERIAL",
    "bom": f"{FABRIC}.BOM",
    "supplier": f"{FABRIC}.SUPPLIER",
    "supplier_material": f"{FABRIC}.SUPPLIER_MATERIAL",
    "plant": f"{FABRIC}.PLANT",
    "plant_material": f"{FABRIC}.PLANT_MATERIAL",
    "ndc_xref": f"{FABRIC}.MATERIAL_NDC_XREF",
    "dc": f"{FABRIC}.DC",
    "dc_inv": f"{FABRIC}.DC_INV",
    "wholesaler": f"{FABRIC}.WHSLR",
    "wholesaler_ship": f"{FABRIC}.WHSLR_SHIP",
}
COMMERCIAL_TABLES = {
    "product": f"{DBX}.core.product",
    "market": f"{DBX}.biz.mkt_def_driver",
    "reject_code": f"{DBX}.ref.rej_code",
    "channel": f"{DBX}.ref.chnl",
    "coverage_tier": f"{DBX}.ref.cvg_tier",
    "territory": f"{DBX}.core.territory",
}


def to_date(value: Any) -> date | None:
    """A date from a parquet date, a datetime or an ISO string."""
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value)[:10])


def to_bool(value: Any) -> bool | None:
    if value is None:
        return None
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value != 0
    return str(value).strip().upper() in {"Y", "YES", "TRUE", "T", "1"}


def strip_ndc(ndc: str | None) -> str | None:
    return ndc.replace("-", "") if ndc else None


def compile_supply(plan: LoadPlan, source: TableSource, as_of: date) -> None:
    rows = {name: source.rows(table) for name, table in SUPPLY_TABLES.items()}
    commercial = {name: source.rows(t) for name, t in COMMERCIAL_TABLES.items()}
    _commercial(plan, commercial)
    product_ndcs = {r["prod_ndc11"] for r in commercial["product"]}
    _network(plan, rows, product_ndcs, as_of)


def _network(
    plan: LoadPlan,
    rows: dict[str, list[SourceRow]],
    product_ndcs: set[str],
    as_of: date,
) -> None:
    ndc_of = {r["MATERIAL_ID"]: r["NDC"] for r in rows["ndc_xref"]}
    for r in rows["material"]:
        plan.node(
            "Material",
            r["MATERIAL_ID"],
            {
                "name": r["MATERIAL_DESC"],
                "type": r["MATERIAL_TYP"],
                "packSize": r.get("PACK_SZ"),
                "ndc": ndc_of.get(r["MATERIAL_ID"]),
            },
        )
    for material_id, ndc in sorted(ndc_of.items()):
        ndc11 = strip_ndc(ndc)
        if ndc11 in product_ndcs:
            plan.rel(
                "IS_PACKAGED_AS",
                "Material",
                material_id,
                "PackagedProduct",
                ndc11,
                {"ndc": ndc},
            )
    for r in rows["bom"]:
        eff_from, eff_to = to_date(r["EFF_FROM"]), to_date(r["EFF_TO"])
        expired = eff_to is not None and eff_to < as_of
        plan.rel(
            "WAS_COMPONENT_OF" if expired else "COMPONENT_OF",
            "Material",
            r["CHILD_MATERIAL_ID"],
            "Material",
            r["PARENT_MATERIAL_ID"],
            {"qtyPer": r.get("QTY_PER"), "effTo": eff_to},
            merge=eff_from,
        )
    for r in rows["supplier"]:
        plan.node(
            "Supplier",
            r["SUPPLIER_ID"],
            {"name": r["SUPPLIER_NM"], "country": r["COUNTRY"], "tier": r["TIER"]},
        )
    for r in rows["supplier_material"]:
        plan.rel(
            "SUPPLIES",
            "Supplier",
            r["SUPPLIER_ID"],
            "Material",
            r["MATERIAL_ID"],
            {
                "qualified": to_bool(r["QUALIFIED_FLG"]),
                "primary": to_bool(r["PRIMARY_FLG"]),
            },
        )
    for r in rows["plant"]:
        plan.node(
            "Plant", r["PLANT_ID"], {"name": r["PLANT_NM"], "country": r["COUNTRY"]}
        )
    for r in rows["plant_material"]:
        plan.rel("MAKES", "Plant", r["PLANT_ID"], "Material", r["MATERIAL_ID"])
    for r in rows["dc"]:
        plan.node(
            "DistributionCenter",
            r["DC_ID"],
            {"name": r["DC_NM"], "region": r["REGION"]},
        )
    for r in rows["dc_inv"]:
        plan.rel(
            "STOCKS", "DistributionCenter", r["DC_ID"], "Material", r["MATERIAL_ID"]
        )
    for r in rows["wholesaler"]:
        plan.node(
            "Wholesaler", r["WHSLR_ID"], {"name": r["WHSLR_NM"], "region": r["REGION"]}
        )
    for r in rows["wholesaler_ship"]:
        plan.rel(
            "SHIPS_TO", "DistributionCenter", r["DC_ID"], "Wholesaler", r["WHSLR_ID"]
        )


def _commercial(plan: LoadPlan, rows: dict[str, list[SourceRow]]) -> None:
    for r in rows["product"]:
        plan.node(
            "PackagedProduct",
            r["prod_ndc11"],
            {
                "pack": r["pack_desc"],
                "brand": r["brand_nm"],
                "molecule": r["molecule"],
                "companyProduct": to_bool(r["co_flg"]),
            },
        )
        plan.node("MedicinalProduct", r["brand_nm"], {"molecule": r["molecule"]})
        plan.rel(
            "PACKAGES",
            "PackagedProduct",
            r["prod_ndc11"],
            "MedicinalProduct",
            r["brand_nm"],
        )
    for r in rows["market"]:
        plan.node("TherapeuticMarket", r["mkt_def"])
        plan.rel(
            "IN_MARKET",
            "PackagedProduct",
            r["prod_ndc11"],
            "TherapeuticMarket",
            r["mkt_def"],
            {"effTo": to_date(r["eff_to"]), "srcFile": r.get("src_file")},
            merge=to_date(r["eff_from"]),
        )
    for r in rows["channel"]:
        plan.node("Channel", r["chnl_cd"], {"name": r["chnl_nm"]})
    for r in rows["coverage_tier"]:
        plan.node("CoverageTier", r["cvg_tier"], {"description": r["cvg_tier_desc"]})
    for r in rows["reject_code"]:
        plan.node("RejectCode", r["rej_rsn_cd"], {"description": r["rej_desc"]})
        plan.node("RejectGroup", r["rej_grp"])
        plan.rel("IN_GROUP", "RejectCode", r["rej_rsn_cd"], "RejectGroup", r["rej_grp"])
    for r in rows["territory"]:
        plan.node("Territory", r["terr_id"], {"name": r["terr_nm"]})
        plan.node("District", r["district_id"])
        plan.rel("IN_DISTRICT", "Territory", r["terr_id"], "District", r["district_id"])
