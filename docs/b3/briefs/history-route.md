# Brief: history-route

Branch `op/b3-history-route`. Track: Phase 3, seed list item "Query-history route fill", backlog item 4 in `docs/b3/backlog.md`. Tag D: B3 fixes the code, and the B2 report only discloses the gap.

## Goal

Some arm D runs call Genie but record no Genie SQL (`genie_calls > 0` and `genie_sql_statements == 0`). `_scored` in `src/pharma_eval/scoring/scores.py` then passes `genie_missing=True` to `route_score`, which gives `route_recall` and `decoy_use` as empty and `crossing` as `unknown`. `first_sql_ok` and `sql_origins` from `sql_use` also see no Genie statement.

The statements Genie ran are in Databricks query history. `pharma-score audit` already reads an exported history with `--query-history-csv` (`_history_csv` in `src/pharma_eval/scoring/cli.py`). For each run it takes the rows that the run's principals ran inside the run's window (`_window` and `audit_transcript` in `src/pharma_eval/scoring/auditor.py`). It keeps the rows the transcript lacks (`history_calls` in `src/pharma_eval/scoring/audit_evidence.py`). This branch lets `pharma-score scores` use the same file to fill those runs' rows.

## Acceptance rules

1. **A run with no Genie SQL gets its rows from the history file:**
   - `pharma-score scores` takes `--query-history-csv`, in the same CSV format as `audit`, read by the same `_history_csv`.
   - The fill applies only to arm D runs with `genie_calls > 0` and `genie_sql_statements == 0`. For such a run, scoring takes the history rows for the run's principals in the run's window, exactly as the audit does. It drops the rows whose SQL the record already holds, the same way `history_calls` does.
   - Each row it keeps becomes an `ExecutedStatement` with these values:
     - platform Databricks, source `"genie"` and tool `"genie_ask"`;
     - the row's SQL, `executed_by` and `start_time`;
     - `error`: the status when the row failed, using the same status rule as `history_calls`, and `None` otherwise.
   - The record's own statements plus those rows then fill these columns, with `route_score` given `genie_missing=False`: `route_recall`, `decoy_use`, `crossing`, `first_sql_ok` and `sql_origins`.
   - Test: one recorded fixture with a `genie_missing` run gets non-empty route rows from the file.
2. **Everything else is unchanged:**
   - Without `--query-history-csv`, `scores.csv` is byte-for-byte the same as before.
   - With the file, a run that has its own Genie SQL keeps its own rows, and so does a run of any other arm.
   - A `genie_missing` run with no history row in its window keeps `unknown`.
   - Test: put these three cases in one table test.

Use one small recorded CSV and recorded run records, either in the test or as one file under `tests/fixtures/`. Make no live call.

## Paths

```paths
src/pharma_eval/scoring/cli.py
src/pharma_eval/scoring/scores.py
src/pharma_eval/scoring/auditor.py
src/pharma_eval/scoring/audit_evidence.py
src/pharma_eval/scoring/scoring_files.py
src/pharma_eval/scoring/audit_history.py
src/pharma_eval/scoring/route.py
tests/fixtures/scoring/
```

`audit_history.py` and `route.py` were added at 13:34Z for cuts that pay for lines only. They take no new behavior.

Tests go in an existing `tests/pharma_eval/` scores or route test file. Docs: the `cli.py` module docstring's `scores` usage line, and the `--query-history-csv` help, which `audit` and `scores` should share. No other doc changes.

## Checks

- Run only the test files you touch, by file, for example `timeout 300 uv run pytest tests/pharma_eval/test_scores_report.py < /dev/null`.
- The fast check, `uv run python scripts/b2/fast_checks.py < /dev/null`, must say CLEAN. It runs the import contracts too.
- Push `op/b3-history-route`, then run `uv run python scripts/b2/ci_wait.py op/b3-history-route <full tip SHA> --worktree <your worktree> < /dev/null` in the background. CI must be fully green.

size estimate: 240 changed lines, counting the cuts that pay for the new lines.

## Rulings already made

- **Reuse, do not copy:** share the window and identity lookup between the audit and scoring by moving it into one function both call. Share the history filter the same way. Do not write a second CSV reader, window rule or status rule. The audit's output must stay the same.
- **Transcripts:** scoring reads a run's transcript (its `transcript_path`) only for the runs the fill applies to, and only when the flag is given.
- **Columns:** the fill changes only the five columns above. The answer score, `score_run`'s SQL list and the governance columns stay as they are.
- **No B2 data:** no new principal, live read or query-history call. The history file is an input that someone else exported.
- **Later:** the report's `D_NOTE` count of runs with no Genie SQL, and its wording, belong to backlog item 5 or the lead's "Later" list, not this branch.
- No new dependency. `RunRecord` and `ExecutedStatement` keep their fields.
- **Line budget:** package `eval` is over its pinned line budgets, so the fast check's ratchet fails any net growth.
  - The branch adds no net source lines and no net test lines in `eval`.
  - It pays for its lines with cuts in the files it owns and the test files it touches. Each cut must keep behavior and output text the same.
  - Good cuts merge duplicated lines, drop dead code, or fold a case into an existing table.
  - Do not pack unrelated constants onto one line just to save lines.
  - List each cut in your report, with its file and what it was.
  - If you cannot reach CLEAN without changing behavior, stop and report.
- **Budget ruling, 2026-11-29T13:34Z:** the first tip, `59e82e4d`, came in at +21 source and +41 test lines. There is no budget exception, because the budgets are pinned. The builder may also make these cuts:
  - **Docstrings:** shorten a docstring or comment in an owned file when it only restates what the code says. A docstring that states a rule, a unit, an order or a reason keeps that meaning. "No other doc changes" covers doc files, not this.
  - **Restructures:** the two the builder named, the `SAMPLE_TOOLS` guard in `notes` and the `_exposed` loop, when behavior is the same.
  - **More files:** behavior-preserving cuts in `audit_history.py` and `route.py`, and in their test files, `test_audit_history.py`, `test_auditor.py` and `test_route.py`.
  - **Tests:** fold existing cases of one rule into a table, in the test files above or `test_scores_report.py`. Each folded case keeps what it checked.
  - **Not allowed:** do not copy the `genie_missing` predicate back inline. Avoid `# noqa: PLR0913` if a smaller signature does the same job, such as one argument that carries the filled statements; otherwise keep it and name it in the report.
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
- **Git:** never write under `.git/info`, change shared git config or start a git gc. Never force-push, and push only `op/b3-history-route`.
- **Warehouse:** `1ad956697a680c71` is never touched.
- **Guard:** the guard refuses a bare `eval` path argument, so use `eval/config` or a full path. A denied command is a finding: report it and do not retry it another way.

## No stalls

- End every script or long command with `< /dev/null`. A stray prompt then gets end of input and exits.
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 900 uv run pytest tests/pharma_eval < /dev/null`. Exit code 124 means the run timed out. Report it.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- Run and probe scripts write one line per step to a log file in scratch. If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Poll GitHub at most once every 60 seconds. `ci_wait.py` already does.
