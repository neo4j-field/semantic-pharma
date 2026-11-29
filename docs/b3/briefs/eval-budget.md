# Brief: eval-budget

Branch `op/b3-eval-budget`. Track: Phase 3, process upkeep for the backlog fixes. Lead ruling 2026-11-29T15:53Z.

## Goal

Package `eval` is far over its line budgets in `scripts/b2/fast_checks.py`: 7942 source lines against 3400 and 7273 test lines against 2300. The ratchet therefore fails any branch that adds a net line in `eval`. Three Phase 3 fixes in a row could not pay for their new lines with honest cuts: `genie-error-sql`, `extract-cap` and `route-metric-views`. This branch gives `eval` a fixed headroom for the rest of B3. Once the headroom is spent, the ratchet works as before.

## Acceptance rules

1. **The budget:** the `"eval"` entry in `BUDGETS` becomes `(8150, 7600)`. That is the 2026-11-29 count of 7942 source and 7273 test lines, plus about 200 source and 300 test lines of B3 headroom. Give it a one-line comment that says so. No other budget, `TEST_RATIO`, `WARN_ONLY` or any other check changes.
2. **The test:** `test_budget_fails_only_on_a_rise_over_budget` in `tests/scripts/test_b2_fast_checks.py` uses fixed numbers around the old 3400. Rewrite its rows from `fc.BUDGETS["eval"][0]`, so they keep the same four cases: a rise that ends over the budget fails; staying at the budget passes; a fall that ends over passes; a rise that ends under passes. If any other test in that file depends on the old `eval` numbers, update it the same way and say so in your report.

**Lead ruling, 2026-11-29T16:01Z:** toq waived the `eval` line budget for one port: daz's lenient scorer, MAIN `bd2eba7a`, in `op/b3-lenient`. It nets +177 source and +183 test lines. So rule 1's numbers become `(8330, 7790)`, which is the old figures plus the port. The comment names the count, the port and the B3 headroom. Rule 2 is unchanged.

## Paths

```paths
scripts/b2/fast_checks.py
tests/scripts/test_b2_fast_checks.py
```

Touch no other file. `scripts/b2/fast_checks.py` is not pinned in `docs/b3/approval.md`. The lead still treats this branch as a pinned-file change: after review, it waits for olliz's go before it merges.

## Checks

- Run only the test file you touch: `timeout 600 uv run pytest tests/scripts/test_b2_fast_checks.py < /dev/null`.
- The fast check, `uv run python scripts/b2/fast_checks.py < /dev/null`, must say CLEAN. The `scripts` package has no budget.
- Push `op/b3-eval-budget`, then run `uv run python scripts/b2/ci_wait.py op/b3-eval-budget <full tip SHA> --worktree <your worktree> < /dev/null` in the background. CI must be fully green.

size estimate: 15 changed lines.

## Rulings already made

- **Fixed numbers:** the budget is two fixed numbers, not a formula, a flag or a setting.
- **Ratio stays:** the 1.2 test ratio is unchanged.
- **Size stop line:** stop and report if the diff passes 60 changed lines.
- Do not `git merge b3` unless the lead asks. If the lead asks, its message names the `ci_wait.py` option to use.

## Key requirements

- **Keep the plan current:** Only the lead edits the plan, `docs/plans/b3-plan.md`, so never edit it. If the work needs more or less than this brief says, stop and say so in your report, because that changes the scope.
- **Keep the implementation simple and in scope:** This brief is the whole scope. Write the least code that meets its acceptance rules. Give each acceptance rule one test, and put the edge cases of one rule in one table-driven test. Add no option, flag, setting or process code this brief does not name.

## Hard limits

- **Offline only:** no live calls, paid calls, deploys, grants, Genie use, warehouse use, AI Gateway calls, Codex calls or Aura resets.
- **Secrets:** never read or name `.env`, `.envrc`, `~/.databrickscfg`, `$PHARMA_SECRETS_DIR` or `~/.config/semantic-pharma`.
- **Tests:** no Docker tests, because the full suite runs in CI. Keep the load light: run only your own test file, by file or node id.
- **B2:** never write to, commit in, or run git or tmux against the B2 tree, `b2`, `b2-start` or the B2 sessions. Never read B2's sealed folder, question files or answer keys, or the B3 sealed area.
- **Data:** never write under `data/`.
- **Git:** never write under `.git/info`, change shared git config or start a git gc. Never force-push, and push only `op/b3-eval-budget`.
- **Warehouse:** `1ad956697a680c71` is never touched.
- **Guard:** the guard refuses a bare `eval` path argument, so use `eval/config` or a full path. A denied command is a finding: report it and do not retry it another way.

## No stalls

- End every script or long command with `< /dev/null`. A stray prompt then gets end of input and exits.
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 900 uv run pytest tests/pharma_eval < /dev/null`. Exit code 124 means the run timed out. Report it.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- Run and probe scripts write one line per step to a log file in scratch. If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Poll GitHub at most once every 60 seconds. `ci_wait.py` already does.
