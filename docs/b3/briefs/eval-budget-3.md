# Brief: eval-budget-3

Branch `op/b3-eval-budget-3`. Track: Phase 4, process upkeep for `new-arms`. The lead wrote this brief at 2026-11-29T19:35Z. **NOT NEEDED, 2026-11-29T20:25Z, by olliz's ruling. No builder starts.** `new-arms` uses the headroom left on `(8557, 7922)`, about 85 source and 187 test lines, and stops and reports if it goes over. The `semantic` raise fell away when `knowledge-gaps` was held.

## Goal

The `eval` line budget in `scripts/b2/fast_checks.py` is `(8557, 7922)`. olliz sized it for four Phase 3 branches only, which are all merged. The Phase 4 branch `new-arms` needs headroom of its own. Its brief, `docs/b3/briefs/new-arms.md`, estimates +65 source and +78 test lines with the 25% margin.

The `semantic` source budget has no headroom once `uc-context` merges. The backlog branch `knowledge-gaps`, `docs/b3/briefs/knowledge-gaps.md`, estimates +115 source lines with the margin. This branch raises both budgets, so olliz gives one go. **The lead starts this builder only after `uc-context` merges, so the base counts include it.**

## Acceptance rules

1. **The budget:** The `"eval"` entry in `BUDGETS` becomes two fixed numbers. Each is the `eval` count on your `b3` base plus the margin: +65 source and +78 tests.
   - **Count:** Measure the count with the fast check's own counter on the base, and give both numbers in your report.
   - **Comment:** Replace the comment above the entry with one line. It gives the date 2026-11-29, the base count and `new-arms`, and says the raise is for that branch only.
   - **`semantic` source:** The source number of the `"semantic"` entry becomes the `semantic` source count on your base plus 115, for `knowledge-gaps` only. Its test number stays as it is, because `semantic` tests are warn-only. Its comment gets the same one-line form.
   - **Nothing else:** No other budget, `TEST_RATIO`, `WARN_ONLY` or check changes.
2. **The test:** `test_budget_fails_only_on_a_rise_over_budget` in `tests/scripts/test_b2_fast_checks.py` must still cover its four cases at the new number:
   - A rise that ends over the budget fails.
   - Staying at the budget passes.
   - A fall that ends over the budget passes.
   - A rise that ends under the budget passes.

   If it already does this with no edit, leave it alone and say so in your report.

## Paths

```paths
scripts/b2/fast_checks.py
tests/scripts/test_b2_fast_checks.py
```

Touch no other file. After review, this branch waits for olliz's merge go.

## Checks

- Run only the test file you touch: `timeout 600 uv run pytest tests/scripts/test_b2_fast_checks.py < /dev/null`.
- The fast check, `uv run python scripts/b2/fast_checks.py < /dev/null`, must say CLEAN. Exit 3 means no slot came free, so run it again.
- Push `op/b3-eval-budget-3` with `git push origin op/b3-eval-budget-3`. Then run `uv run python scripts/b2/ci_wait.py op/b3-eval-budget-3 <full tip SHA> --worktree <your worktree> < /dev/null` in the background. CI must be fully green.

size estimate: 8 changed lines.

## Rulings already made

- **Fixed numbers:** The budget is two fixed numbers, not a formula, a flag or a setting.
- **Ratio stays:** The 1.2 test ratio does not change.
- **Size stop line:** Stop and report if the diff passes 30 changed lines.
- **Merging b3:** Do not `git merge b3` unless the lead asks. If it does, its message names the `ci_wait.py` option to use. `git fetch` is denied, so a merge always uses the local ref.

## Key requirements

- **Keep the plan current:** Only the lead edits the plan, `docs/plans/b3-plan.md`, so never edit it. If the work needs more or less than this brief says, stop and say so in your report, because that changes the scope.
- **Keep the implementation simple and in scope:** This brief is the whole scope. Write the least code that meets its acceptance rules. Give each acceptance rule one test, and put the edge cases of one rule in one table-driven test. Add no option, flag, setting or process code this brief does not name.

## Hard limits

- **Offline only:** No live calls, paid calls, deploys, grants, Genie use, warehouse use, AI Gateway calls, Codex calls or Aura resets.
- **Secrets:** Never read or name `.env`, `.envrc`, `~/.databrickscfg`, `$PHARMA_SECRETS_DIR` or `~/.config/semantic-pharma`.
- **Tests:** No Docker tests, because the full suite runs in CI. Keep the load light, and run only your own test file.
- **B2 and MAIN:** Never write to, commit in, or run git or tmux against the B2 tree, the main checkout, `main`, `b2`, `b2-start` or the B2 sessions. Never read B2's sealed folder, question files or answer keys, the B3 sealed area, or `semantic-pharma-b3-scratch/`.
- **Data:** Never write under `data/`.
- **Git:** Never write under `.git/info`, change shared git config or start a git gc. Never force-push, and push only `op/b3-eval-budget-3`. Stage by path.
- **Warehouse:** `1ad956697a680c71` is never touched.
- **Guard:** The guard refuses a bare `eval` path argument, so use a full path. A denied command is a finding. Report it, and do not retry it another way.

## No stalls

- End every script or long command with `< /dev/null`. A stray prompt then gets end of input and exits.
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 900 uv run pytest tests/pharma_eval < /dev/null`. Exit code 124 means the run timed out. Report it.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- Run and probe scripts write one line per step to a log file in scratch. If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Poll GitHub at most once every 60 seconds. `ci_wait.py` already does.
