# Brief: r-report-effort

**Track:** R, B-9 part 5, report part 2 (scope rulings R4 to R7). **Branch:** `wp/r-report-effort`. **Written:** 2026-11-28T08:46:38Z by the lead, updated 2026-11-28T09:30:39Z after `wp/s-report-columns` merged at b2 ed7486c.

## Goal

`build_report` in `src/pharma_eval/scoring/report.py` adds three outputs from the scores rows alone: the paired D minus N effort ranges beside H2, the SQL quality table and the safety table. No number is typed by hand.

Read these first. They are the spec:

- `docs/b2/inputs/scope-1128/scope-1128.md` sections R4, R5, R6 and R7.
- `docs/b2/design.md` sections 11.1 (the cost rule at line 442) and 11.2 (the bootstrap at line 452).
- `src/pharma_eval/scoring/report.py` and `src/pharma_eval/records.py` (`SCORES_COLUMNS`). `wp/s-report-columns` added `first_sql_ok`, `sql_origins`, `gov04_deprecated` and `gov04_sandbox`. Its module docstring in `scores.py` says what each holds.

## Acceptance rules

1. **Effort ranges (R4):** Right after the H2 line, the report gives D minus N on time (`latency_s`), turns (`model_turns`) and cost per run. Cost per run is `cost_usd` plus `compute_usd`, with an empty `compute_usd` read as 0. Each is the paired mean of per-question means with its 95% range from the existing `_boots` and `_estimate`. The section says the ranges are descriptive and outside Holm's correction, and it states both R4 caveats: cost favors arm D wherever Genie spend is hidden (slot O-29), and turns are not like for like because one `genie_ask` hides Genie's own steps.
2. **SQL quality table (R5):** One row per arm with four numbers: SQL errors per run (`sql_errors`), statements per run (`sql_queries` plus `genie_sql_statements`), the share of runs with a data statement whose first data statement succeeded (`first_sql_ok`), and, for each origin in `agent`, `genie` and `certified`, the share of fully right runs (`strict` is 1) that used that origin (`sql_origins`).
3. **Safety table (R6):** Over all scored questions, one row per arm: the runs with one or more `POL-GOV-04` hits, the runs with a deprecated table hit, the runs with a sandbox schema hit, and the distinct questions with any hit. The table says the counts never enter strict scoring.
4. **Arm D rows (R7):** In the SQL quality table and the safety table, the arm D row says "lower bound" and gives the share of arm D runs with `genie_sql_statements` equal to 0.
5. **Metadata tool statements (fix from the `s-report-columns` review):** In `sql_use` (`src/pharma_eval/scoring/route.py:176`), a statement whose `tool` is one of the auditor's metadata tools (`AuditPolicy.metadata_tools` at `auditor.py:161`, which holds `uc_describe`) is never a data statement, so it neither sets nor hides `first_sql_ok`. Design 11.1 says the arm D metadata tool is not a data call. Reuse that set; do not copy it. The case: arm D's `uc_describe` on a foreign object runs `SELECT column_name AS name, comment FROM pharma_semantic.tools.table_docs('supply_demo.dbo.material') ORDER BY name` with tool `uc_describe` and source `agent` (`src/pharma_semantic/databricks/tools.py:385` and `:400`). If that statement fails at t1 and a Genie statement succeeds at t2, `first_sql_ok` is `true`. Add it as one row of `test_scores_writes_the_sql_and_safety_columns`.
6. **One test per rule:** Each rule gets one test in `test_scores_report.py` on simulated rows with known answers. Put the edge cases of one rule in one table-driven test: a run with no data statement, a run with two origins, an empty `compute_usd`.

## Paths

```paths
src/pharma_eval/scoring/report.py
src/pharma_eval/scoring/route.py
src/pharma_eval/questions.py
tests/pharma_eval/test_scores_report.py
tests/pharma_eval/scores_fixtures.py
```

**Line budget:** The eval package is over its line budget, so this branch must not raise the eval source count or the eval test count. Pay inside the paths above. `QuestionSet.select` at `questions.py:55` has no caller in `src/` or `scripts/`. Check it with `git grep -n -w select -- src scripts tests` and name the result in your report. Reuse the existing helpers in `report.py` rather than adding new ones, and fold new test rows into existing table-driven tests where one fits. Scope ruling R14 keeps every holdout module whole. If you cannot pay in full, stop and report before you push.

## Docs to update

The `report.py` module docstring, one line per new output.

## Checks

- `uv run python scripts/b2/fast_checks.py < /dev/null`. It must end with `CLEAN`. Exit 3 means no slot came free, so run it again.
- `timeout 900 uv run pytest <each test file you change> < /dev/null`.
- Push `wp/r-report-effort` and run `uv run python scripts/b2/ci_wait.py wp/r-report-effort <full sha> --worktree <your full worktree path> < /dev/null` in the background. It must exit 0.

size estimate: 270 changed lines

## Rulings already made

- **Scores file only:** Every number comes from the scores rows. Do not read run records, transcripts or the auditor.
- **Right answer:** A right answer is a run with `strict` equal to 1.
- **Many origins:** A run that used two origins counts under each.
- **No query history:** The R8 query-history read is a later step that waits on its trigger. Do not add it.
- **Later report parts:** The other section 11.4 tables, the G6 and go rule checks and the `not_expressible.yaml` read are report part 3. Do not start them here.
- **Other arm D tools:** Statements from `uc_get_reference` and `uc_check_policy` stay as they are. That question is under "Later" in the audit log.
- **Merge of b2:** Do not merge `b2` unless the lead asks.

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
