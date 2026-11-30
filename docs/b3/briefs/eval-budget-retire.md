# Brief: eval-budget-retire

Branch `op/b3-eval-budget-retire`. Track: O6, the first item. The lead wrote this brief at 2026-11-30T14:34Z. At the `eval-budget-7` GO, olliz ruled that retiring the `eval` line budget is O6's first item. Since O2, seven budget branches raised it one fix at a time, and each one waited on a ruling. The merge base is the `b3` tip the builder starts from, and the builder reports it.

## Goal

Package `eval` gets no line budget, the way `scripts` already has none. Every other budget, `WARN_ONLY`, and the 1.2 test ratio stay as they are.

## Acceptance rules

1. **No `eval` budget:** In `BUDGETS` in `scripts/b2/fast_checks.py`, the `"eval"` entry becomes `(None, None)`. Replace the comment above it with one line, for example `# 2026-11-30 retired at O6 start, olliz's ruling at the eval-budget-7 GO`. A rise of any size in `eval` source or test lines then gives no budget failure.
2. **The other checks stay:** `budget_failures` still fails a package with a budget on a rise that ends over it. The 1.2 test ratio is unchanged.

## Tests

- `test_budget_fails_only_on_a_rise_over_budget` reads `fc.BUDGETS["eval"][0]`, which is now `None`. Point it at a package that keeps a source budget, such as `infra`. Keep its four cases: a rise that ends over the budget fails, staying at the budget passes, a fall that ends over passes, and a rise that ends under passes. That covers rule 2.
- For rule 1, turn `test_scripts_tests_have_no_budget` into one table-driven test of the entries with no budget. Its rows are `scripts` tests, `eval` source and `eval` tests, each rising by a large amount with an empty result. Do not add a separate test.
- Change no other test.

## Paths

```paths
scripts/b2/fast_checks.py
tests/scripts/test_b2_fast_checks.py
```

Touch no other file.

## Checks

- Run only the test file you touch: `timeout 600 uv run pytest tests/scripts/test_b2_fast_checks.py < /dev/null`.
- The fast check, `uv run python scripts/b2/fast_checks.py < /dev/null`, must say CLEAN. Exit 3 means no slot came free, so run it again.
- Push `op/b3-eval-budget-retire` with `git push origin op/b3-eval-budget-retire`. Then run `uv run python scripts/b2/ci_wait.py op/b3-eval-budget-retire <full tip SHA> --worktree <your worktree> < /dev/null` in the background. CI must be fully green.

## Report

- The base SHA, and the `eval` source and test counts the fast check reports.
- The four counts: fast check exit 3s, denied calls, fix rounds and `git merge b3` commits.

size estimate: 15 changed lines.

## Rulings already made

- **Only `eval`:** No other budget changes. `semantic`, `infra` and the rest keep their numbers. `WARN_ONLY` is unchanged.
- **Ratio stays:** The 1.2 test ratio does not change, and no package is excused from it.
- **No new code:** `budget_failures` already skips a `None` limit, as `scripts` shows. If it does not skip it for `eval`, stop and report instead of adding a branch.
- **Size stop line:** Stop and report if the diff passes 40 changed lines.
- **Merging b3:** Do not `git merge b3` unless the lead asks. If it does, its message names the `ci_wait.py` option to use. `git fetch` is denied, so a merge always uses the local `b3` ref.

## Key requirements

- **Keep the plan current:** Only the lead edits the plan, `docs/plans/b3-plan.md`, so never edit it. If the work needs more or less than this brief says, stop and say so in your report, because that changes the scope.
- **Keep the implementation simple and in scope:** This brief is the whole scope. Write the least code that meets its acceptance rules. Give each acceptance rule one test, and put the edge cases of one rule in one table-driven test. Add no option, flag, setting or process code this brief does not name.

## Hard limits

- **Offline only:** No live calls, paid calls, deploys, grants, Genie use, warehouse use, AI Gateway calls, Anthropic API calls, Codex calls or Aura resets.
- **Secrets:** Never read or name `.env`, `.envrc`, `~/.databrickscfg`, `$PHARMA_SECRETS_DIR` or `~/.config/semantic-pharma`.
- **Tests:** No Docker tests, because the full suite runs in CI. Keep the load light, and run only your own test file.
- **B2 and MAIN:** Never write to, commit in, or run git or tmux against the B2 tree, the main checkout, `main`, `b2`, `b2-start` or the B2 sessions. Never read B2's sealed folder, question files, answer keys or run records, the B3 sealed area, or `semantic-pharma-b3-scratch/`.
- **Data:** Never write under `data/`.
- **Git:** Never write under `.git/info`, change shared git config or start a git gc. Never force-push, and push only `op/b3-eval-budget-retire`. Stage by path.
- **Warehouse:** `1ad956697a680c71` is never touched.
- **Guard:** The guard refuses a bare `eval` path argument and a `git grep` whose text holds the word `eval`, so use full paths. A denied command is a finding. Report it, and do not retry it another way, such as with another counting tool.

## No stalls

- End every script or long command with `< /dev/null`. A stray prompt then gets end of input and exits.
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 900 uv run pytest tests/pharma_eval < /dev/null`. Exit code 124 means the run timed out. Report it.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- Run and probe scripts write one line per step to a log file in scratch. If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Poll GitHub at most once every 60 seconds. `ci_wait.py` already does.
