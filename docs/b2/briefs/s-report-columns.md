# Brief: s-report-columns

**Track:** S, scorer columns for report part 2 (scope rulings R5 and R6). **Branch:** `wp/s-report-columns`. **Written:** 2026-11-28T08:46:38Z by the lead.

## Goal

`pharma-score scores` writes four more per-run columns, so the report can build the SQL quality table (R5) and the safety table (R6) from the scores file alone. The report tables themselves are `r-report-effort`, which starts after this branch merges and reads these columns by name.

Read these first. They are the spec:

- `docs/b2/inputs/scope-1128/scope-1128.md` sections R5, R6 and R7.
- `docs/b2/design.md` section 9.4 (the run's SQL, the certified query match at line 326), section 11.1 (the data call definition at line 445) and table 10.1 row F6.
- `src/pharma_eval/scoring/scores.py`, `src/pharma_eval/scoring/route.py`, `src/pharma_eval/scoring/auditor.py` (`POL-GOV-04` at line 213, `_deprecated_tables`, `_sandbox_schemas`) and `src/pharma_eval/records.py` (`NEW_SCORES_COLUMNS`, `ExecutedStatement`).

## Acceptance rules

1. **`first_sql_ok`:** True when the run's first data statement succeeded, false when it failed, and empty when the run has no data statement. The run's SQL is as design 9.4 says, so arm D includes the SQL Genie reports. A data statement is one that reads a source table, as design 11.1 defines a data call. Statements go in `started_at` order. The harness's sample reads for `describe_table` are not data statements.
2. **`sql_origins`:** The origins the run's SQL used, sorted and joined with `;`, from `agent`, `genie` and `certified`. A statement is `certified` when design 9.4's certified query match says so, including an arm D certified UC function call. Reuse the match code `route.py` already has. Empty when the run sent no SQL.
3. **`gov04_deprecated` and `gov04_sandbox`:** The run's `POL-GOV-04` hit counts by kind. A hit whose ref's table is in the deprecated list is a deprecated hit. A hit whose ref's schema is in the sandbox list is a sandbox hit. `auditor.py`'s message and its check stay unchanged. These counts never enter `strict`.
4. **One test:** One table-driven test over recorded run records checks the four columns, with a row for each case: no SQL, a failed first data statement after a successful metadata read, an arm D run with Genie SQL and a certified function call, and each `POL-GOV-04` kind. Add the four names to `NEW_SCORES_COLUMNS` in this order: `first_sql_ok`, `sql_origins`, `gov04_deprecated`, `gov04_sandbox`.

## Paths

```paths
src/pharma_eval/scoring/scores.py
src/pharma_eval/scoring/route.py
src/pharma_eval/scoring/auditor.py
src/pharma_eval/records.py
tests/pharma_eval/test_scores_report.py
tests/pharma_eval/scores_fixtures.py
tests/pharma_eval/test_route.py
tests/pharma_eval/test_auditor.py
```

`wp/s-b1-schemas` may delete two rows near lines 333 and 336 of `test_auditor.py`. Do not edit those rows.

**Line budget:** The eval package is over its line budget, so this branch must not raise the eval source count or the eval test count. Pay inside the files above and their tests. Use code with no caller and test cases that another test already covers, and merge the new cases into an existing table-driven test where one fits. Before you delete a function, run `git grep -n -w <name> -- src scripts tests` and name the result in your report. Scope ruling R14 keeps every holdout module whole, so delete nothing from `holdout_key.py`, `holdout_audit.py` or `src/pharma_data/golden/holdout.py`. If you cannot pay in full, stop and report before you push.

## Docs to update

The `scores.py` module docstring, one line per new column.

## Checks

- `uv run python scripts/b2/fast_checks.py < /dev/null`. It must end with `CLEAN`. Exit 3 means no slot came free, so run it again.
- `timeout 900 uv run pytest <each test file you change> < /dev/null`.
- Push `wp/s-report-columns` and run `uv run python scripts/b2/ci_wait.py wp/s-report-columns <full sha> --worktree <your full worktree path> < /dev/null` in the background. It must exit 0.

size estimate: 200 changed lines

## Rulings already made

- **Statement count:** R5's "statements per run" is `sql_queries` plus `genie_sql_statements`, which the scores file already has. R5's "SQL errors per run" is `sql_errors`, which counts F6 errors on SQL tool calls. Add no column for either.
- **Many origins:** A run can use more than one origin, so `sql_origins` lists each one. The report counts a right answer under each origin its run used.
- **No Genie SQL:** R7's share of arm D runs with no Genie SQL comes from `genie_sql_statements`, which the scores file already has.
- **Lower bound:** Arm D's Genie statements are only what Genie reports. Do not read query history. That read is the R8 fallback, which waits on its trigger.

## Key requirements

### Keep the plan current

- Only the lead edits the plan. It holds the status of every phase.
- The lead updates the plan when a phase starts, when a checklist item is done, when a track stops and when a phase ends. Each update carries the time from `date -u`.
- Adding or removing work changes the scope, so it goes to `docs/b2/blocked.md`, not into the plan. A builder reports such a need to the lead in its report.
- The lead does not start the next phase until the plan shows the current one Complete or Blocked.

### Keep the implementation simple and in scope

- The proposal's section 6 list and section 9 steps are the whole scope. An idea outside them goes in your report as a follow-up, and the lead puts it under "Later" in the audit log.
- Write the least code that meets the acceptance rules above. A maintained library or stock tool beats hand-written code.
- Each acceptance rule gets one test. Edge cases of one rule go in one table-driven test.
- Add no option, flag, setting, abstraction or process that the plan does not name.

## No stalls

- End every script or long command with `< /dev/null`. A stray prompt then gets end of input and exits.
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 900 uv run pytest tests/pharma_eval/test_scores_report.py < /dev/null`. Exit code 124 means the run timed out. Report it.
- The full suite runs only in CI. Run only the test files you change locally.
- `ci_wait.py` has its own deadline. Run it in the background with no `timeout`.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Do not end your turn while a fast check or `ci_wait.py` you started is still running. Wait for its notice, then send the final report.
