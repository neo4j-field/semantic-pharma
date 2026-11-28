# Brief: r-report-failures

**Track:** R, B-9 part 8, report part 3c. **Branch:** `wp/r-report-failures`. **Written:** 2026-11-28T12:27Z by the lead.

## Goal

`build_report` in `src/pharma_eval/scoring/report.py` adds report tables 12, 13 and 14 from design section 11.4. Each table comes from the scores rows. No number is typed by hand. The scores rows get two new columns, `batch` and `failure`, so the report can tell the sections and the failure classes apart.

Read these first. They are the spec:

- **Design section 10.1:** the error classes F1 to F7.
- **Design section 9.4:** "Missing Genie SQL" and "Partial D routes".
- **Design section 11.2:** "Drift".
- **Design section 11.4:** tables 12, 13 and 14, and the two question sets.
- **The code:**
  - `src/pharma_eval/records.py`: `RunRecord`, `stop_reason`, `context_too_long` and the scores columns;
  - `src/pharma_eval/agent/plan.py:94-118`: run ids, batches and replicates;
  - `src/pharma_eval/scoring/scores.py` and `src/pharma_eval/scoring/route.py:179-195`;
  - all of `src/pharma_eval/scoring/report.py`;
  - `tests/pharma_eval/scores_fixtures.py`.

## Acceptance rules

1. **Batch column:** scores.csv gains a `batch` column. It holds the run record's `batch`, and it is filled the same way as the other `RunRecord` columns.
2. **Failure column:** scores.csv gains a `failure` column. It holds the first class that fits, from design 10.1:
   - `F1`: the run's last attempt is an infra error;
   - `F3`: the context grew too long;
   - `F4`: `stop_reason` is `max_turns`;
   - `F5`: the final answer is empty after strip;
   - otherwise empty.

   F2 runs have no scores row. F6 is not a failure. F7 is counted from the Genie columns, as rule 4 says. Scores do not change.
3. **Table 12, drift (Scored):**
   - **Sections:** A section is one `(batch, replicate)` pair. The sections are ordered by their earliest `started_at`, so the first is B2.a and the second is B2.b.
   - **One section:** The table body says "one section, no drift", with no rows.
   - **Two sections:** The table has one row per arm. Each row gives the paired gap, as the second section's per-question strict mean minus the first's, with its 95% range from `_boots` and `_estimate`. An arm and question without a run in both sections raises a `ConfigError` that names them.
   - **More than two sections:** This raises a `ConfigError` that names the sections.
   - **Genie learning flag:** Below the table, the report prints one line that flags possible Genie learning **[O-23]**. It prints the line only when arm D's range excludes zero and both the W and N ranges include it, as design 11.2 says.
4. **Table 13, failed runs (Scored):** The table has one row per arm. Each row gives:
   - the run count;
   - the count of each class: F1, F3, F4, F5 and F7. F7 is a run with `genie_calls` above 0 and `genie_sql_statements` 0;
   - the sum of `failed_quotes`, which is the facts that failed the quote check;
   - the primary metric with F1 runs left out, as strict [95% range], over the questions that still have a run on that arm, with that question count.
5. **Table 14, missing Genie route scores (Cross-source):** The table has one row per arm. Each row gives the runs that have a route score cell and the runs whose `crossing` is `unknown`. Use the same cross-source rows as table 4.
6. **Set names:** Tables 12 and 13 name their question set with the existing `SCORED` line. Table 14 names it the way table 4 does.
7. **Placement:** The three tables go after table 11 and before `## D against N`, in order. Do not move any table that is there now.
8. **One test per rule:** Each rule gets one test on simulated rows with known answers. Put the edge cases of one rule in one table-driven test. Examples:
   - a run that fits two failure classes;
   - one section, three sections, and a missing pair;
   - a flag shown and a flag not shown;
   - a question whose runs on one arm are all F1.

## Paths

```paths
src/pharma_eval/records.py
src/pharma_eval/scoring/report.py
src/pharma_eval/scoring/scores.py
src/pharma_eval/scoring/cli.py
src/pharma_eval/scoring/compare.py
src/pharma_eval/scoring/route.py
src/pharma_eval/scoring/extract.py
tests/pharma_eval/
```

- **Budget-only files:** `cli.py`, `compare.py`, `route.py` and `extract.py` are listed only to pay the line budget.
- **Test files not to touch:**
  - `test_governance_check.py` and `test_auditor.py`, which this brief does not need;
  - `test_supply_demo_fence.py`, which belongs to `wp/x-neo4j-load`.
- **Holdout modules:** Scope ruling R14 keeps every holdout module whole. Do not cut `holdout_audit.py`, `holdout_key.py` or the checks in their tests.

**Line budget:** The eval package is over its line budget. This branch must not raise the eval source count or the eval test count.

- **Reuse:** Use `_question_means`, `_wtl`, `_mean`, `_ci`, `_boots`, `_estimate`, `_table`, `_by_arm` and the grouped-table helper from part 3b.
- **Source:** Make safe compressions in the files above, with no change in behavior.
- **Tests:** Fold tests in `tests/pharma_eval/` that check the same behavior into one table-driven test, and share repeated fixtures. Never drop a check that no other test makes.
- **Size:** Lines deleted to pay the budget do not count toward the size estimate or your stop limit. Added lines still count.

The test ratio rule (at most 1.2 added test lines per added source line) is pinned and is never waived. If you cannot pay in full, stop and report before you push, with the numbers.

## Docs to update

- The `report.py` module docstring, with one line per new table, and the `build_report` docstring.
- The `scores.py` module docstring, with one line per new column.

## Checks

- `uv run python scripts/b2/fast_checks.py < /dev/null`. It must end with `CLEAN`. Exit 3 means no slot came free, so run it again.
- `timeout 900 uv run pytest <each test file you change> < /dev/null`.
- Push `wp/r-report-failures`. Then run `uv run python scripts/b2/ci_wait.py wp/r-report-failures <full sha> --worktree <your full worktree path> < /dev/null` in the background. It must exit 0.

size estimate: 170 changed lines

## Rulings already made

- **Sections by batch and replicate:** The plan file is not written yet. B2.a and B2.b may be two sections of one phase, which differ by `replicate`, or two phases, which differ by `batch`. The `(batch, replicate)` key covers both layouts. Do not read the plan file.
- **Scores rows only:** Every number comes from the scores rows. Do not read run records, transcripts or the auditor in the report.
- **Strict only:** Drift and the F1-out metric use the strict score, as table 1 does.
- **No F2 or F6 column:** F2 runs have no scores row, and F6 is not a failure.
- **No query-history line:** The report does not state the 10% query-history trigger from design 9.4. The existing D note already gives the share.
- **Later report parts:** Tables 7, 15 to 19 and 22 to 24, the [O-4] feature list, and the G6 and go rule checks are later report parts. Do not start them here.
- **Merge of b2:** Do not merge `b2` unless the lead asks. When the lead asks, run `git merge b2`. `git fetch` is denied.
- **Untracked files:** You may remove your own untracked probe files. Delete them before the fast check.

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
