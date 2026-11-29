# Brief: semantic-budget

Branch `op/b3-semantic-budget`. Track: Phase 4, process upkeep for fix 1, `uc-context`. The lead wrote this brief at 2026-11-29T17:44Z from olliz's budget GO in the review of `uc-context` revision 2, as toq relayed it. olliz allowed the raise to ride on `op/b3-eval-budget-2` only if that branch was not yet pushed. It was already pushed, so the raise gets its own branch.

## Goal

The `semantic` source budget in `scripts/b2/fast_checks.py` is 5100. olliz measured `b3` `c7a8c0c2` at 11756 `semantic` source lines. `budget_failures()` fails any rise while a package is over its budget, so `uc-context` needs an explicit ceiling. olliz approved +100 source lines for `uc-context` only.

## Acceptance rules

1. **The budget:** The source number of the `"semantic"` entry in `BUDGETS` becomes the `semantic` source count on your `b3` base plus 100. That is 11856 if the count is still 11756.
   - **Count:** Count it the way `fast_checks.py` counts it, and give the count in your report.
   - **Test number:** The test number, 3450, does not change, and `("semantic", "tests")` stays in `WARN_ONLY`.
   - **Comment:** Add a one-line comment above the entry. It gives the date 2026-11-29, the count it was taken at, and `uc-context`, and says the raise is for that branch only. A suggested text: `# 2026-11-29 11756 +100: uc-context only`.
   - **Nothing else:** No other budget, `TEST_RATIO`, `WARN_ONLY` entry or check changes.
2. **The test:** If a test in `tests/scripts/test_b2_fast_checks.py` reads the old `semantic` numbers, update it so it still covers its cases at the new number, and say so. If none does, leave the file alone and say so in your report.

## Paths

```paths
scripts/b2/fast_checks.py
tests/scripts/test_b2_fast_checks.py
```

Touch no other file. After review, this branch waits for olliz's look before it merges. olliz reviews it with `uc-context` revision 3.

## Checks

- Run only the test file named above: `timeout 600 uv run pytest tests/scripts/test_b2_fast_checks.py < /dev/null`.
- The fast check, `uv run python scripts/b2/fast_checks.py < /dev/null`, must say CLEAN. Exit 3 means no slot came free, so run it again.
- Push `op/b3-semantic-budget` with `git push origin op/b3-semantic-budget`. Then run `uv run python scripts/b2/ci_wait.py op/b3-semantic-budget <full tip SHA> --worktree <your worktree> < /dev/null` in the background. CI must be fully green.

size estimate: 2 changed lines.

## Rulings already made

- **Fixed number:** The budget is one fixed number, not a formula, a flag or a setting.
- **olliz's conditions:** The `uc-context` builder stops if `semantic` source goes over +100. Any later `semantic` source growth cuts lines or comes back for a ruling.
- **Size stop line:** Stop and report if the diff passes 20 changed lines.
- **Merging b3:** Do not `git merge b3` unless the lead asks. If it does, its message names the `ci_wait.py` option to use. `git fetch` is denied, so a merge always uses the local ref.

## Key requirements

- **Keep the plan current:** Only the lead edits the plan, `docs/plans/b3-plan.md`, so never edit it. If the work needs more or less than this brief says, stop and say so in your report, because that changes the scope.
- **Keep the implementation simple and in scope:** This brief is the whole scope. Write the least code that meets its acceptance rules. Give each acceptance rule one test, and put the edge cases of one rule in one table-driven test. Add no option, flag, setting or process code this brief does not name.

## Hard limits

- **Offline only:** No live calls, paid calls, deploys, grants, Genie use, warehouse use, AI Gateway calls, Codex calls or Aura resets.
- **Secrets:** Never read or name `.env`, `.envrc`, `~/.databrickscfg`, `$PHARMA_SECRETS_DIR` or `~/.config/semantic-pharma`.
- **Tests:** No Docker tests, because the full suite runs in CI. Keep the load light, and run only your own test file.
- **B2 and main:** Never write to, commit in, or run git or tmux against the B2 tree, the main checkout, `main`, `b2`, `b2-start` or the B2 sessions. Never read B2's sealed folder, question files or answer keys, the B3 sealed area, or `semantic-pharma-b3-scratch/`.
- **Data:** Never write under `data/`.
- **Git:** Never write under `.git/info`, change shared git config or start a git gc. Never force-push, and push only `op/b3-semantic-budget`. Stage by path.
- **Warehouse:** `1ad956697a680c71` is never touched.
- **Guard:** The guard refuses a bare `eval` path argument, so use a full path. A denied command is a finding. Report it, and do not retry it another way.

## No stalls

- End every script or long command with `< /dev/null`. A stray prompt then gets end of input and exits.
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 900 uv run pytest tests/pharma_eval < /dev/null`. Exit code 124 means the run timed out. Report it.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- Run and probe scripts write one line per step to a log file in scratch. If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Poll GitHub at most once every 60 seconds. `ci_wait.py` already does.
