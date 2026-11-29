# Brief: report-wording

Branch `op/b3-report-wording`. Track: Phase 3, seed list item "Report wording", backlog item 5 in `docs/b3/backlog.md`. Tag D: B3 fixes the code, and the B2 report only discloses the gap.

## Goal

Three kinds of rendered text in `src/pharma_eval/scoring/report.py` do not say what they mean:

1. **"%":** the rendered report writes "%" where it should say "percent". This happens in table headers such as "strict [95% range]", in the H2 and RANGES sentences, and in `SPEC`'s "{:.1f}%".
2. **`PARTIAL`:** it renders as "partial: 0 arm D cross-source runs have crossing unknown". The word "partial" is a label with no meaning, and the count has no total.
3. **`D_NOTE`:** the SQL-quality note renders as "lower bound: 0.25 of arm D runs have no Genie SQL". The number is a fraction, not a count, and the note does not say which figures are a lower bound or why.

## Acceptance rules

1. **The rendered report spells out "percent":** no line of the rendered report holds a "%" sign. Each place now says "percent", for example "strict [95 percent range]" and "12.5 percent". The module docstring and comments are not rendered, so they may keep "%".
2. **The two arm D notes say what they mean:**
   - The `PARTIAL` note names the count and the total, and says those runs' crossing is unknown. For example: "3 of 12 arm D cross-source runs have crossing unknown, because their Genie SQL was not recorded". It drops the "partial:" label.
   - The `D_NOTE` note gives a count and a total, not a fraction. It says that arm D's SQL-quality figures are a lower bound because those runs' Genie SQL was not recorded. For example: "3 of 12 arm D runs have no Genie SQL, so arm D's SQL-quality counts are a lower bound".
   - Each count stays the same: `PARTIAL` counts arm D runs with crossing unknown, and `D_NOTE` counts arm D runs with `genie_sql_statements == 0`. Only the wording and the total change.

Give rule 1 one test over a rendered report from the existing fixtures. Rule 2 is one table test over the two rendered notes, with a zero case and a non-zero case for each.

## Paths

```paths
src/pharma_eval/scoring/report.py
```

Tests go in `tests/pharma_eval/test_scores_report.py`, which already checks these strings. Docs: none.

## Checks

- Run only the test files you touch, by file, for example `timeout 300 uv run pytest tests/pharma_eval/test_scores_report.py < /dev/null`.
- The fast check, `uv run python scripts/b2/fast_checks.py < /dev/null`, must say CLEAN.
- Push `op/b3-report-wording`, then run `uv run python scripts/b2/ci_wait.py op/b3-report-wording <full tip SHA> --worktree <your worktree> < /dev/null` in the background. CI must be fully green.

size estimate: 90 changed lines, counting the cuts that pay for the new lines.

## Rulings already made

- Change wording only. Every count, table, column and order stays the same, except for the totals that rule 2 adds to the two notes.
- Do not add a helper that formats percentages. Change the literal text in place.
- **Line budget:** package `eval` is over its pinned line budgets, so the fast check's ratchet fails any net growth.
  - The branch adds no net source lines and no net test lines in `eval`.
  - It pays for its lines with cuts in `report.py` and the test files you touch. Each cut must keep behavior and output text the same, apart from the wording this brief changes.
  - Good cuts merge duplicated lines, drop dead code, or fold a case into an existing table.
  - You may shorten a docstring or comment that only restates the code. A docstring that states a rule, a unit, an order or a reason keeps that meaning.
  - Do not pack unrelated constants onto one line just to save lines.
  - List each cut in your report, with its file and what it was.
  - If you cannot reach CLEAN without changing behavior, stop and report.
- **Size stop line:** the size estimate counts the cuts. Stop and report only if the diff passes 400 changed lines.
- Do not `git merge b3` unless the lead asks. If the lead asks, its message names the `ci_wait.py` option to use.

## Key requirements

- **Keep the plan current:** Only the lead edits the plan, `docs/plans/b3-plan.md`, so never edit it. If the work needs more or less than this brief says, stop and say so in your report, because that changes the scope.
- **Keep the implementation simple and in scope:** This brief is the whole scope. Write the least code that meets its acceptance rules. Give each acceptance rule one test, and put the edge cases of one rule in one table-driven test. Add no option, flag, setting or process code this brief does not name.

## Hard limits while B2 runs

- **Offline only:** no live calls, paid calls, deploys, grants, Genie use, warehouse use, AI Gateway calls, Codex calls or Aura resets.
- **Secrets:** never read or name `.env`, `.envrc`, `~/.databrickscfg`, `$PHARMA_SECRETS_DIR` or `~/.config/semantic-pharma`.
- **Tests:** no Docker tests, because the full suite runs in CI. Keep the load light: run only your own tests, by file or node id.
- **B2:** never write to, commit in, or run git or tmux against the B2 tree, `b2`, `b2-start` or the B2 sessions. Never read B2's sealed folder, question files or answer keys.
- **Data:** never write under `data/`.
- **Git:** never write under `.git/info`, change shared git config or start a git gc. Never force-push, and push only `op/b3-report-wording`.
- **Warehouse:** `1ad956697a680c71` is never touched.
- **Guard:** the guard refuses a bare `eval` path argument, so use `eval/config` or a full path. A denied command is a finding: report it and do not retry it another way.

## No stalls

- End every script or long command with `< /dev/null`. A stray prompt then gets end of input and exits.
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 900 uv run pytest tests/pharma_eval < /dev/null`. Exit code 124 means the run timed out. Report it.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- Run and probe scripts write one line per step to a log file in scratch. If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Poll GitHub at most once every 60 seconds. `ci_wait.py` already does.
