# Brief: redesign-budget-2

Branch `op/b3-redesign-budget-2`. Track: phase R3. The user ruled on 2026-12-06: after the last R2 branch merges, raise the source budget to the post-R2 size plus about 5%, with the reason logged. All R2 code is merged at b3 `b56d06b1`. Read `docs/b3/briefs/redesign-common.md` first. Its rules bind this brief.

## Goal

CI's Checks job fails on line budgets, because the `semantic` source is above its `13300` budget. This branch raises that one number once, to the post-R2 size plus about 5%. The margin covers the R3 branches still to come, `dry-run-n` and `r5-inputs`.

## Acceptance rules

1. **Measure first:** At your base, measure the `semantic` source lines the way `fast_checks.py` measures them for `BUDGETS`, and report the number as N.
2. **The budget:** The source number in the `"semantic"` entry of `BUDGETS` becomes N × 1.05, rounded up to the next multiple of 50. Replace the comment above the entry with one line: `# 2026-12-07 <N> +5%: post-R2 size, user ruling 2026-12-06, b3-improved.md R3`. No other budget, the entry's second number, `TEST_RATIO`, `WARN_ONLY` or any check changes.
3. **The test:** `test_budget_fails_only_on_a_rise_over_budget` in `tests/scripts/test_b2_fast_checks.py` still covers its four cases at the new number. If it does with no edit, say so. Update any other test in that file that depends on the old `semantic` number, and say so.
4. **Report the rest:** Run `fast_checks.py` at your tip, and report every remaining FAIL or WARN line word for word. That includes the test ratio and the `semantic tests` warning. Change none of them; the driver decides those.

## Paths

```paths
scripts/b2/fast_checks.py
tests/scripts/test_b2_fast_checks.py
```

## Stop line

Stop and report if the diff passes 20 changed lines.
