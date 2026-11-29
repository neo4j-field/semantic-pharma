# Operator backlog

This file lists items that only the operator can decide, logged while the operator is away. Agents settle every other question among themselves. Each item says what it needs and who raised it. Remove an item once it's done.

The rule came from the operator on 2026-11-29 at about 17:00Z: no dialogs; agents resolve with each other where they can and log the rest here.

## Open

1. **Push main.** Two commits are local only. The first adds the Haiku check, the GQ17 check and the platform cost to `docs/runs/b2-report.md`, with this file's update. The second names recorded and billed cost apart in the report. Raised by daz.

## Done on 2026-11-29

- Items 2, 3 and 4 got the operator's go. The GQ17 key is right, and the miss was in the extraction prompt. B3 fix 1 was relayed to toq. The B2 platform cost was read from billing and copied for B3 without IDs. The B2 report has all three.

## Optional, no decision needed

- **B1 under the lenient rule.** B1 could be rescored offline with `pharma_eval.scoring.lenient`, the same way B2 was. Nobody has asked for this.
- **Stale link.** `docs/plans/langgraph.md` still links to `grader.py`, which no longer exists. This is a one-line docs fix, held until someone asks for it.
