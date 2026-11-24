"""Scoring rules for supplier exposure and recovery decisions."""

from __future__ import annotations

import re
from collections.abc import Sequence
from typing import Any

from pharma_eval.scoring.checker_format import date_within, ndc_mentioned, normalize
from pharma_eval.scoring.checker_models import CheckInput, Fact, _key
from pharma_eval.scoring.checker_text import (
    contains_any,
    contains_any_word,
    first_position,
    number_anywhere,
    snippets,
)


def _overlap(
    answer: str, rows: Sequence[dict[str, Any]], name_key: str, id_key: str | None
) -> int:
    low = normalize(answer)
    hits = 0
    for row in rows:
        name_hit = normalize(row[name_key]) in low
        id_hit = id_key is not None and row.get(id_key, "\0") in answer
        hits += int(name_hit or id_hit)
    return hits


def _named_by_product(low: str, name: str) -> bool:
    """The product's brand appears, and its pack size when the name has one."""
    name = normalize(name)
    pack = re.search(r"(\d+(?:\.\d+)?)\s*ml", name)
    brand = name.split(" ")[0]
    return brand in low and (
        pack is None
        or re.search(rf"{re.escape(pack.group(1))}\s*-?\s*ml", low) is not None
    )


def _products_named(answer: str, products: Sequence[dict[str, Any]]) -> bool:
    """Every product appears, by NDC, finished good or product name.

    Key entries carry an ``ndc11`` and some mix of ``finished_good`` and
    ``product``. A product name is matched only when the entry has one, so an entry
    without it still matches by NDC or finished good.
    """
    low = normalize(answer)
    for product in products:
        name = str(product.get("product") or "")
        fg = str(product.get("finished_good") or "")
        if not (
            ndc_mentioned(answer, product["ndc11"])
            or (bool(name) and _named_by_product(low, name))
            or (bool(fg) and fg.lower() in low)
        ):
            return False
    return True


def check_supplier_exposure(inp: CheckInput) -> list[Fact]:
    po = _key(inp.key, "next_open_po")
    accounts = max(
        _overlap(
            inp.answer,
            _key(inp.key, "top_customers_systems")[:10],
            "account",
            "account_id",
        ),
        _overlap(
            inp.answer,
            _key(inp.key, "top_accounts_clinic_level")[:10],
            "account",
            "account_id",
        ),
    )
    payers = _overlap(inp.answer, _key(inp.key, "top_payers")[:10], "payer", None)
    return [
        Fact(
            "next ship date", date_within(inp.answer, po["promised_ship_dt"]), main=True
        ),
        Fact(
            "affected products",
            _products_named(inp.answer, _key(inp.key, "affected_products")),
            main=True,
        ),
        Fact(
            "top accounts overlap >= 8",
            accounts >= 8,
            main=False,
            detail=f"{accounts} of 10",
        ),
        Fact(
            "top payers overlap >= 8", payers >= 8, main=False, detail=f"{payers} of 10"
        ),
    ]


def check_single_source(inp: CheckInput) -> list[Fact]:
    products = _key(inp.key, "commercial_products")
    materials = sorted({m for p in products for m in p["via"]})
    low = normalize(inp.answer)
    total = _key(inp.key, "trx_13w_at_risk")
    return [
        Fact("commercial products", _products_named(inp.answer, products), main=True),
        Fact(
            "single-source materials",
            all(m.lower() in low for m in materials),
            main=False,
            detail=", ".join(materials),
        ),
        Fact(
            "TRx at risk within 2%",
            number_anywhere(inp.answer, total, 0.02),
            main=False,
        ),
    ]


UNCOVERED_WORDS = (
    "no qualified",
    "not qualified",
    "unqualified",
    "isn't qualified",
    "not covered",
    "no covered",
    "uncovered",
    "exposed",
    "no alternate",
    "no backup",
    "not yet qualified",
    "no approved",
)


def check_alternate_supplier(inp: CheckInput) -> list[Fact]:
    facts = []
    for material in _key(inp.key, "materials"):
        rm = material["material"]
        alt = material["alternates"][0]["supplier"]
        lines = snippets(inp.answer, rm, window=400)
        if material["qualified_alternate"]:
            ok = any(alt.lower() in normalize(s) for s in lines)
            facts.append(Fact(f"{rm} covered by {alt}", ok, main=False))
        else:
            ok = any(contains_any(s, UNCOVERED_WORDS) for s in lines)
            facts.append(Fact(f"{rm} not covered", ok, main=True))
    facts.append(
        Fact(
            "exposed products",
            _products_named(inp.answer, _key(inp.key, "exposed_products")),
            main=False,
        )
    )
    return facts


NOW_WORDS = (
    "already",
    "now",
    "today",
    "currently",
    "this week",
    "imminent",
    "stocked out",
    "out of stock",
    "within days",
    "within a day",
)


def check_recovery_allocation(inp: CheckInput) -> list[Fact]:
    stockouts = _key(inp.key, "dc_east_stockout").values()
    stockout_now = contains_any_word(inp.answer[:1200], NOW_WORDS) or any(
        date_within(inp.answer, d, 3) for d in stockouts
    )
    order = _key(inp.key, "allocation_order")
    tier_a = [r for r in order if r["tier"] == "A"]
    first_other = next((r for r in order if r["tier"] != "A"), None)
    positions = [
        first_position(inp.answer, (r["customer"], r["account_id"])) for r in tier_a
    ]
    other_pos = (
        first_position(inp.answer, (first_other["customer"], first_other["account_id"]))
        if first_other
        else -1
    )
    tier_a_first = all(p >= 0 for p in positions) and (
        other_pos < 0 or max(positions) < other_pos or "tier a" in normalize(inp.answer)
    )
    constrained = any(
        contains_any(
            s,
            (
                "constrain",
                "same",
                "also",
                "s-104",
                "rm-221",
                "not a",
                "won't help",
                "can't",
                "cannot",
            ),
        )
        for s in snippets(inp.answer, "cyclosporine", window=300)
    )
    return [
        Fact("stockout now", stockout_now, main=True),
        Fact(
            "recovery date within 3 days",
            date_within(inp.answer, _key(inp.key, "recovery_at_dc"), 3),
            main=False,
        ),
        Fact("Tier A health systems first", tier_a_first, main=False),
        Fact("Cyclosporine OS constrained too", constrained, main=False),
    ]
