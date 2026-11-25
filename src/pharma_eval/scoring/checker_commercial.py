"""Scoring rules for commercial, prescriber, and lineage questions."""

from __future__ import annotations

import re

from pharma_eval.scoring.checker_format import normalize
from pharma_eval.scoring.checker_models import CheckInput, Fact, _key
from pharma_eval.scoring.checker_text import (
    SHARE_DOWN_RE,
    SHARE_UP_RE,
    contains_any,
    first_position,
    has_word,
    trend_near,
    value_near,
    value_position,
)

_ME_ID_RE = re.compile(r"\bME\d{6,}\b")

CHANNEL_LABELS: dict[str, tuple[str, ...]] = {
    "Commercial": ("commercial",),
    "Cash/Discount": ("cash/discount", "cash / discount", "cash", "discount card"),
    "Medicaid FFS": ("medicaid ffs", "ffs", "fee-for-service", "fee for service"),
    "Managed Medicaid": ("managed medicaid",),
    "Health Exchange": ("health exchange", "exchange"),
    "Medicare Part D": ("medicare part d", "part d"),
}
PRODUCT_LABELS: dict[str, tuple[str, ...]] = {
    "TEARSOL": ("tearsol",),
    "CYCLOSPORINE GENERIC": (
        "cyclosporine generic",
        "generic cyclosporine",
        "cyclosporine (generic)",
    ),
    "CYCLOMIST": ("cyclomist",),
    "HYDROVA": ("hydrova",),
}


def channel_labels(channel: str) -> tuple[str, ...]:
    """Labels for a key channel. Spaces around a slash do not matter, so the key's
    'Cash / Discount' gets the 'Cash/Discount' labels."""
    return CHANNEL_LABELS.get(re.sub(r"\s*/\s*", "/", channel), (channel,))


def check_share_by_channel(inp: CheckInput) -> list[Fact]:
    facts = []
    for row in _key(inp.key, "by_channel"):
        labels = channel_labels(row["channel"])
        ok = value_near(inp.answer, labels, row["share_13w"], 0.01)
        facts.append(Fact(f"share {row['channel']}", ok, main=True))
    facts.append(
        Fact(
            "Commercial trending up",
            trend_near(inp.answer, CHANNEL_LABELS["Commercial"], SHARE_UP_RE),
            main=False,
        )
    )
    facts.append(
        Fact(
            "Medicare Part D trending down",
            trend_near(inp.answer, CHANNEL_LABELS["Medicare Part D"], SHARE_DOWN_RE),
            main=False,
        )
    )
    return facts


def check_rejection_rate(inp: CheckInput) -> list[Fact]:
    rates = {r["product"]: r["rejection_rate"] for r in _key(inp.key, "rates")}
    top = _key(inp.key, "top_product")
    top_group = _key(inp.key, "reject_groups")[0]["group"]
    top_plan = _key(inp.key, "top_plans_by_pa_rate")[0]["plan"]
    group_labels = (
        top_group.lower().replace("_", " "),
        top_group.lower(),
        "prior auth",
        "prior-auth",
        "pa required",
    )
    plan_name = re.split(r"\s[-\u2013]\s", top_plan)[0]
    return [
        Fact(f"top product {top}", has_word(inp.answer, top.lower()), main=True),
        Fact(
            f"{top} rate", value_near(inp.answer, (top,), rates[top], 0.01), main=True
        ),
        Fact(
            f"top reject group {top_group}",
            contains_any(inp.answer, group_labels),
            main=False,
        ),
        Fact(
            f"top plan {plan_name}",
            contains_any(inp.answer, (plan_name.lower(),)),
            main=False,
        ),
    ]


def check_ic_attainment(inp: CheckInput) -> list[Fact]:
    under = set(_key(inp.key, "under_70pct"))
    facts = []
    for rep in _key(inp.key, "reps"):
        labels = (rep["rep_id"], rep["rep"])
        ok = value_near(inp.answer, labels, rep["attainment"], 0.02)
        main = rep["rep_id"] in under
        facts.append(Fact(f"attainment {rep['rep_id']}", ok, main=main))
    return facts


def _prescriber_named(answer: str, low: str, name: str) -> bool:
    """The key writes 'Last, First'. Accept that, or 'First Last' with or without
    'Dr.' in front."""
    if normalize(name) in low:
        return True
    last, comma, first = name.partition(",")
    return bool(comma) and has_word(answer, f"{first.strip()} {last.strip()}")


def check_uncalled_prescribers(inp: CheckInput) -> list[Fact]:
    detail = _key(inp.key, "detail")
    key_ids = {d["prscrbr_me"] for d in detail}
    low = normalize(inp.answer)
    found = {
        d["prscrbr_me"]
        for d in detail
        if d["prscrbr_me"] in inp.answer
        or _prescriber_named(inp.answer, low, d["prscrbr_nm"])
    }
    extra = set(_ME_ID_RE.findall(inp.answer)) - key_ids
    count_stated = any(
        has_word(inp.answer, str(n)) and contains_any(inp.answer, ("prescriber",))
        for n in (len(key_ids), len(key_ids) - 5)
    )
    facts = [
        Fact(
            "prescribers found (>= 20 of the key)",
            len(found) >= len(key_ids) - 5,
            main=True,
            detail=f"{len(found)} of {len(key_ids)}",
        ),
    ]
    dropped = set(inp.key.get("dropped_by_13w_window", ()))
    if dropped:
        # Both correct readings (25, or 20 when day 90 counts) keep these
        # prescribers. Only the wrong 13-week dry-eye window drops them.
        facts.append(
            Fact(
                "no 13-week window (keeps the prescribers it drops)",
                dropped <= found,
                main=True,
                detail=f"{len(dropped & found)} of {len(dropped)}",
            )
        )
    return [
        *facts,
        Fact("count stated (25 or 20)", count_stated, main=False),
        Fact(
            "few prescribers outside the key",
            len(extra) <= 2,
            main=False,
            detail=f"{len(extra)} extra",
        ),
    ]


def check_switching(inp: CheckInput) -> list[Fact]:
    rows = _key(inp.key, "switched_to")
    top = _key(inp.key, "top")
    labels = [PRODUCT_LABELS.get(r["product"], (r["product"],)) for r in rows]
    mentions = [first_position(inp.answer, lbl) for lbl in labels]
    present = [p for p in mentions if p >= 0]
    top_labels = PRODUCT_LABELS.get(top, (top,))
    top_pos = first_position(inp.answer, top_labels)
    facts = [
        Fact(f"top product {top}", top_pos >= 0 and top_pos == min(present), main=True)
    ]
    share_pos = [
        value_position(inp.answer, lbl, r["share"], 0.02)
        for lbl, r in zip(labels, rows, strict=True)
    ]
    for row, pos in zip(rows, share_pos, strict=True):
        facts.append(Fact(f"share {row['product']}", pos >= 0, main=False))
    facts.append(
        Fact(
            "products ranked in key order",
            all(p >= 0 for p in share_pos) and share_pos == sorted(share_pos),
            main=False,
        )
    )
    return facts


HEAD_CHARS = 600
SAME_DEFINITION_NO = (
    "differ",
    "different",
    "not the same",
    "aren't the same",
    "are not the same",
    "isn't the same",
    "is not the same",
    "not defined the same",
    "two definitions",
    "inconsistent",
)


HEDGES = (
    "can't confirm",
    "cannot confirm",
    "couldn't find",
    "could not find",
    "can't tell",
    "cannot tell",
    "probably",
    "unclear",
    "not sure",
    "may be",
)


def check_paid_rate_lineage(inp: CheckInput) -> list[Fact]:
    low = normalize(inp.answer)
    head = inp.answer[:HEAD_CHARS]
    same = bool(_key(inp.key, "same_definition"))
    says_differ = contains_any(head, SAME_DEFINITION_NO) and not contains_any(
        head, HEDGES
    )
    return [
        Fact("names raw_3p.clmlns_adj", "clmlns_adj" in low, main=True),
        Fact("names adj_stat", "adj_stat" in low, main=False),
        Fact("says the definitions differ", says_differ != same, main=False),
        Fact("explains reversals", "revers" in low, main=False),
    ]
