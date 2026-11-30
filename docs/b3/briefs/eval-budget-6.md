# Brief: eval-budget-6

Branch `op/b3-eval-budget-6`. Track: the direct API, the budget for `direct-api`. The lead wrote this brief at 2026-11-30T00:08Z, after `direct-api` stopped unpushed with only the `eval` line budget failing. The merge base is the `b3` tip the builder starts from, and the builder reports it. This branch merges only after olliz sets the numbers.

## Goal

The `eval` line budget in `scripts/b2/fast_checks.py` is `(8691, 8061)`, from `eval-budget-5`, for `b3-families` only. `direct-api` measured +94 source and +143 test lines in `eval`, against its base counts of 8596 and 7947. This branch adds that room on top, for `direct-api` only, so the two branches can merge in either order.

## Acceptance rules

1. **The budget:** The `"eval"` entry in `BUDGETS` becomes `(8785, 8204)`, unless the lead's message gives olliz's numbers in their place. Here is how those numbers are built:
   - **The `direct-api` counts:** +94 source and +143 test lines, measured by its fast check.
   - **Source:** 8691 plus 94 is 8785.
   - **Tests:** 8061 plus 143 is 8204.
   - **Count check:** First measure the `eval` source and test lines at your base the way `fast_checks.py` measures them for `BUDGETS`, and report both numbers. If they are not 8596 and 7947, stop and report.

   Replace the existing comment above the entry with a one-line comment, like the earlier ones. A suggested text: `# 2026-11-30 8691 +94, tests 8061 +143: direct-api, on top of b3-families`. No other budget, `TEST_RATIO`, `WARN_ONLY` or any other check changes.
2. **The test:** `test_budget_fails_only_on_a_rise_over_budget` in `tests/scripts/test_b2_fast_checks.py` reads `fc.BUDGETS["eval"][0]`. It must still cover its four cases at the new number:
   - A rise that ends over the budget fails.
   - Staying at the budget passes.
   - A fall that ends over the budget passes.
   - A rise that ends under the budget passes.

   If it already does this with no edit, leave it alone and say so in your report. If any other test in that file depends on the old `eval` numbers, update it the same way and say so.

## Paths

```paths
scripts/b2/fast_checks.py
tests/scripts/test_b2_fast_checks.py
```

Touch no other file.

## Checks

- Run only the test file you touch: `timeout 600 uv run pytest tests/scripts/test_b2_fast_checks.py < /dev/null`.
- The fast check, `uv run python scripts/b2/fast_checks.py < /dev/null`, must say CLEAN. Exit 3 means no slot came free, so run it again.
- **Commit message:** The commit message says the raise is for `direct-api`, on top of `b3-families`.
- Push `op/b3-eval-budget-6` with `git push origin op/b3-eval-budget-6`. Then run `uv run python scripts/b2/ci_wait.py op/b3-eval-budget-6 <full tip SHA> --worktree <your worktree> < /dev/null` in the background. CI must be fully green.

## Report

- Give the `eval` source and test counts at your base, the base SHA, and the tuple you set.
- The four counts: fast check exit 3s, denied calls, fix rounds and `git merge b3` commits.

size estimate: 2 changed lines.

## Rulings already made

- **Fixed numbers:** The budget is two fixed numbers, not a formula, a flag or a setting.
- **Ratio stays:** The 1.2 test ratio does not change. Any ratio waiver for `direct-api` goes to olliz before its merge, with the measured numbers.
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
- **Git:** Never write under `.git/info`, change shared git config or start a git gc. Never force-push, and push only `op/b3-eval-budget-6`. Stage by path.
- **Warehouse:** `1ad956697a680c71` is never touched.
- **Guard:** The guard refuses a bare `eval` path argument, so use a full path. A denied command is a finding. Report it, and do not retry it another way.

## No stalls

- End every script or long command with `< /dev/null`. A stray prompt then gets end of input and exits.
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 900 uv run pytest tests/pharma_eval < /dev/null`. Exit code 124 means the run timed out. Report it.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- Run and probe scripts write one line per step to a log file in scratch. If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Poll GitHub at most once every 60 seconds. `ci_wait.py` already does.
