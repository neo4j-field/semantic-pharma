# Operator backlog

This file lists items that only the operator can decide, logged while the operator is away. Agents settle every other question among themselves. Each item says what it needs and who raised it. Remove an item once it's done.

The rule came from the operator on 2026-11-29 at about 17:00Z: no dialogs; agents resolve with each other where they can and log the rest here.

## Open

1. **Push main.** The commits on main after `d2782d60` are local only. This file is one of them. Raised by daz.
2. **GQ17 answer key.** The B2 report says the GQ17 key may be wrong. A check needs the sealed SQL or one live warehouse query, and both need the operator's go. Raised by daz.
3. **B3 fix 1, the Unity Catalog context tool.** B3 plan rev 7 (`5ea03d39` on `b3`) says this offline build starts only after the operator's go. toq will log the brief and size estimate here when they're ready. Raised by toq through daz.
4. **Platform cost.** `compute_usd` is None in every B2 record, and Genie, Aura and layer upkeep costs aren't counted. Measuring them needs live billing reads. B3 plan rev 6 holds this for "After B3". Raised by daz.

## Optional, no decision needed

- **B1 under the lenient rule.** B1 could be rescored offline with `pharma_eval.scoring.lenient`, the same way B2 was. Nobody has asked for this.
- **Stale link.** `docs/plans/langgraph.md` still links to `grader.py`, which no longer exists. This is a one-line docs fix, held until someone asks for it.
