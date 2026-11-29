# Brief: holdout-audit

Branch `op/b3-holdout-audit`. Track: Phase 3, seed list item "Holdout audit", backlog item 2 in `docs/b3/backlog.md`. Tag D: B3 fixes the code, and the B2 report only discloses the gap.

## Goal

`holdout_audit` in `src/pharma_eval/scoring/holdout_audit.py` scans what each eval run's agent saw. `_agent_inputs` skips holdout runs. So when every run in a batch is a holdout run, the audit scans no agent input at all and still prints PASS. The summary's only hint is `eval 0`, and `scanned N texts` counts just the published files. A reader cannot tell a clean scan from no scan.

## Acceptance rules

1. **A batch with no eval runs says so:**
   - When every record in `runs.jsonl` is a holdout run, the summary holds one named line saying that no agent input was scanned because every run is a holdout run. The line names counts only, never a key value or question text.
   - The other checks still run as today: the holdout flags, the `scores.csv` holdout column, `scores.csv` and `report.md`. Their findings decide the verdict as today, so a batch with no other finding still passes.
   - A batch with at least one eval run gets no such line, and its output is unchanged.

One test, built from the file's existing fixtures. It checks that the all-holdout batch shows the line and passes, and that a mixed batch has no such line. If both fit, make it one table test with two rows.

## Paths

```paths
src/pharma_eval/scoring/holdout_audit.py
```

Tests go in the existing `tests/pharma_eval/test_holdout_audit.py`. Docs: if the module docstring says what the audit does with eval runs, update that line. No other doc changes.

## Checks

- Run `timeout 300 uv run pytest tests/pharma_eval/test_holdout_audit.py < /dev/null`, by file only.
- The fast check, `uv run python scripts/b2/fast_checks.py < /dev/null`, must say CLEAN.
- Push `op/b3-holdout-audit`, then run `uv run python scripts/b2/ci_wait.py op/b3-holdout-audit <full tip SHA> --worktree <your worktree> < /dev/null` in the background. CI must be fully green.

size estimate: 30 changed lines.

## Rulings already made

- The verdict does not change. With no eval runs, there is no eval agent input that holdout text could reach, so passing is right. The fix only makes the summary say so.
- The new line goes in `summary`, not in `findings`.
- No new option, flag, exit code or dependency. Do not change `cli.py`.
- **Line budget:** package `eval` is over its pinned line budgets, so the fast check's ratchet fails any net growth. The branch adds no net source lines and no net test lines in `eval`. It pays for its lines with cuts in `holdout_audit.py` and in `tests/pharma_eval/test_holdout_audit.py` (or another `tests/pharma_eval/` file you already touch) that keep behavior and output text the same. Good cuts merge duplicated lines, drop dead code, or fold a case into an existing table. Do not pack unrelated constants onto one line just to save lines. List each cut in your report, with its file and what it was. If you cannot reach CLEAN without changing behavior, stop and report.
- Do not `git merge b3` unless the lead asks. If the lead asks, its message names the `ci_wait.py` option to use.

## Key requirements

- **Keep the plan current:** Only the lead edits the plan, `docs/plans/b3-plan.md`, so never edit it. If the work needs more or less than this brief says, stop and say so in your report, because that changes the scope.
- **Keep the implementation simple and in scope:** This brief is the whole scope. Write the least code that meets its acceptance rules. Give each acceptance rule one test, and put the edge cases of one rule in one table-driven test. Add no option, flag, setting or process code this brief does not name.

## Hard limits while B2 runs

- **Offline only:** no live calls, paid calls, deploys, grants, Genie use, warehouse use, AI Gateway calls, Codex calls or Aura resets.
- **Secrets:** never read or name `.env`, `.envrc`, `~/.databrickscfg`, `$PHARMA_SECRETS_DIR` or `~/.config/semantic-pharma`.
- **Tests:** no Docker tests, because the full suite runs in CI. Keep the load light: run only your own tests, by file or node id.
- **B2:** never write to, commit in, or run git or tmux against the B2 tree, `b2`, `b2-start` or the B2 sessions. Never read B2's sealed folder, question files or answer keys.
- **Git:** never write under `.git/info`, change shared git config or start a git gc. Never force-push, and push only `op/b3-holdout-audit`.
- **Warehouse:** `1ad956697a680c71` is never touched.
- **Guard:** the guard refuses a bare `eval` path argument, so use `eval/config` or a full path. A denied command is a finding: report it and do not retry it another way.

## No stalls

- End every script or long command with `< /dev/null`. A stray prompt then gets end of input and exits.
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 900 uv run pytest tests/pharma_eval < /dev/null`. Exit code 124 means the run timed out. Report it.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- Run and probe scripts write one line per step to a log file in scratch. If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Poll GitHub at most once every 60 seconds. `ci_wait.py` already does.
