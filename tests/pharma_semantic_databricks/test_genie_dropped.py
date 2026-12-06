"""The shared knowledge items the Genie space leaves out [S4].

Served means what the item parity test means for arm D: the item's key and its
main text appear in the space. That test's ITEMS give the whole item set.
"""

from __future__ import annotations

import copy
from typing import Any

from pharma_semantic.databricks import genie
from pharma_semantic.databricks.context import BuildContext

from .knowledge_parity.test_item_parity import ITEMS, _leaves, _lines, _uc


def _served(space: dict[str, Any]) -> set[str]:
    lines = _lines(_leaves(space))
    text = " ".join(lines)
    out = set()
    for item, needles in ITEMS.items():
        want = [_uc(v) for v in needles]
        if item.startswith("concept_relationships:"):
            ok = any(all(v in line for v in want) for line in lines)
        else:
            ok = all(v in text for v in want)
        if ok:
            out.add(item)
    return out


def test_dropped_plus_served_items_are_the_whole_item_set(
    ctx: BuildContext, space: dict[str, Any]
) -> None:
    dropped = genie.dropped_items(ctx.kb, space)
    served = _served(space)
    assert dropped == sorted(dropped)
    assert not set(dropped) & served
    assert set(dropped) | served == ITEMS.keys()


def test_an_item_cut_from_the_space_is_listed(
    ctx: BuildContext, space: dict[str, Any]
) -> None:
    cut = copy.deepcopy(space)
    cut["instructions"]["text_instructions"] = []
    rules = {f"business_rules:{r.id}" for r in ctx.kb.business_rules}
    assert not rules & set(genie.dropped_items(ctx.kb, space))
    assert rules <= set(genie.dropped_items(ctx.kb, cut))
