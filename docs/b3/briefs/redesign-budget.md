# Brief: redesign-budget

Branch `op/b3-redesign-budget`. Track: phase R2 of `docs/b3/b3-improved.md`. The driver wrote this brief on 2026-12-06. Read `docs/b3/briefs/redesign-common.md` first. Its rules bind this brief.

## Goal

The `semantic` source line budget in `scripts/b2/fast_checks.py` is `11858`, and the `semantic` source is exactly 11858 lines. Lanes A to D all add `semantic` source, so every one of them would fail the fast check. This branch raises the budget once, for the whole redesign, before any lane merges.

## Acceptance rules

1. **Count check:** First measure the `semantic` source lines at your base the way `fast_checks.py` measures them for `BUDGETS`, and report the number. If it is not 11858, stop and report.
2. **The budget:** The `"semantic"` entry in `BUDGETS` becomes `(13300, 3450)`. That is the lanes' estimates, lane A +400, lane B +360, lane C +400 and lane D +80, plus about 1% margin. Replace the comment above the entry with one line: `# 2026-12-06 11858 +1442: the B3 redesign lanes A to D, b3-improved.md R2`. No other budget, `TEST_RATIO`, `WARN_ONLY` or check changes.
3. **The test:** `test_budget_fails_only_on_a_rise_over_budget` in `tests/scripts/test_b2_fast_checks.py` must still cover its four cases at the new number. If it already does with no edit, leave it and say so. Update any other test in that file that depends on the old `semantic` numbers, and say so.

## Paths

```paths
scripts/b2/fast_checks.py
tests/scripts/test_b2_fast_checks.py
```

## Stop line

Stop and report if the diff passes 20 changed lines.
