# Brief: cross-layer

Branch `op/b3-cross-layer`. Track: lane E, second branch, of `docs/b3/b3-improved.md`, phase R2. The driver wrote this brief on 2026-12-06, when lane E was split. Read `docs/b3/briefs/redesign-common.md` first. Its rules bind this brief. This branch starts after lanes B and C merge into `b3`.

## Goal

Every mirrored pair has one schema, and one test that runs both sides and checks the contract's "equal when" rule. This branch carries rules 1, 7 and 8 of `docs/b3/briefs/arms.md`. Read that brief's rules as written.

## Acceptance rules

1. **Rule 1, schemas:** As `arms.md` rule 1. The descriptions are the ones lanes B and C gave in their reports, which the driver passes on.
2. **Rule 7, cross-layer tests:** As `arms.md` rule 7. Start from lane E's commit `9d9c5ff8` on `op/b3-arms`'s first build, with `git cherry-pick 9d9c5ff8` onto your new branch. Wire `tests/pharma_semantic_shared/cross_layer/sides.py` to lanes B and C's entry points, and remove every `xfail` mark. Each test then passes.
3. **Rule 8, description and prompt tests:** As `arms.md` rule 8.
4. **Readings already made:** P4 steps are returned as stored, not reversed. P7 has its own test through the seam, and P8 keeps `test_purpose_agreement.py`. The `uc_` row of the term map is a plain text replace. The lane reviewer checks each one against the contract.

## Paths

```paths
src/pharma_semantic/shared/tool_contract.py
tests/pharma_semantic_shared/cross_layer/
```

## Stop line

Stop and report if the diff passes 600 changed lines.
