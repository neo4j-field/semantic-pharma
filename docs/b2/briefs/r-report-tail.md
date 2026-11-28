# Brief: r-report-tail

**Track:** R, B-9 report part 3f. **Branch:** `wp/r-report-tail`. **Written:** 2026-11-28T20:23:25Z by the lead.

## Goal

The report code in `src/pharma_eval/scoring/report.py` builds every table in design section 11.4 except tables 15, 17, 18 and 24. This branch adds tables 17 and 24, whose inputs exist now. Tables 15 and 18 need runs that do not exist yet and get a later brief.

- **Table 17, B1 re-score agreement:** `docs/b2/c1-rescore.md` says "The report's table 17 is this table, with the two-reading questions Q4, Q6 and Q11."
- **Table 24, knowledge one platform cannot express:** Design section 3 and 11.4 item 24 read `semantic/shared/parity/not_expressible.yaml`. The operator's ruling stamped 15:35Z, in the audit log, adds that the report lists the knowledge neither arm got. Those are the `open_gaps` in `tests/pharma_semantic_databricks/knowledge_parity/item_parity.yaml`.

## Acceptance rules

1. **Table 17:** The report has a `## Table 17: B1 re-score agreement` section, placed after table 16 and before table 19. It copies, unchanged, the table lines under the `## Agreement, all 180 runs` heading of `docs/b2/c1-rescore.md`, then its `**Two readings:**` line. A file with no such heading or no table under it raises `ConfigError`, as `table_19` does for the design doc. Reuse the `table_19` read for both: one helper that takes the path and the heading, not two copies.
2. **Table 24:** The D against N section ends with `### Table 24: items a platform cannot express`, after table 23.
   - It gives one row per `not_expressible.yaml` entry, with the item, platform and reason. An empty list prints one fixed line saying no item is listed.
   - Below it, a `Knowledge neither arm got` table gives one row per `open_gaps` pattern in `item_parity.yaml`, with the pattern and the platforms it is open on, joined in sorted order. A pattern open on only one platform is listed the same way.
   - A malformed file raises an error. Validate with a small frozen Pydantic model, as the parity test's `Gap` and `OpenGap` do. Do not import from `tests/`.
3. **Inputs by path:** `cmd_report` passes the two new inputs the same way it passes `table_19(DESIGN)`, as fixed repo paths next to `DESIGN` in `src/pharma_eval/scoring/cli.py`. Add no new command-line option.

**Tests:** Extend `tests/pharma_eval/test_scores_report.py`. Rule 1 gets one test that a fixture file's table and two-readings line reach the report in place, plus a table-driven test for the missing heading and missing table cases. Rule 2 gets one table-driven test: an empty list, one entry, and open gaps on one and on both platforms. Check the rendered rows, not only that the headings exist.

## Paths

```paths
src/pharma_eval/scoring/report.py
src/pharma_eval/scoring/cli.py
tests/pharma_eval/test_scores_report.py
```

**Line budget:** The eval source budget is tight. Earlier report branches kept eval source level or lower by folding repeated code. If the fast check fails a budget or the pinned 1.2 test ratio, stop before you push and report the counts. The lead then cuts scope.

## Docs to update

Update the docstring list at the top of `report.py` for tables 17 and 24. No other doc changes.

## Checks

- `uv run python scripts/b2/fast_checks.py < /dev/null`. It must end with `CLEAN`. Exit 3 means no slot came free, so run it again.
- `timeout 900 uv run pytest tests/pharma_eval/test_scores_report.py < /dev/null`.
- Push `wp/r-report-tail` and run `uv run python scripts/b2/ci_wait.py wp/r-report-tail <full sha> --worktree <your full worktree path> < /dev/null` in the background. It must exit 0.
- Make no live call and no model call.

size estimate: 120 changed lines

## Rulings already made

- **Tables 15 and 18 wait:** Table 15 needs the second extraction of design 9.6 [O-28], and table 18 needs the second-model runs of C-12. Neither exists yet, so they are left out here.
- **Table 17 source:** The table is the C-1 doc's agreement table as committed. The report does not recompute it from B1's `grades.jsonl`, which lives outside git.
- **Neither arm:** Under the 15:35Z ruling, the open gaps left at the tag are knowledge neither arm got, and the report lists them.

## Key requirements

### Keep the plan current

- Only the lead edits the plan. It holds the status of every phase.
- The lead updates the plan when a phase starts, when a checklist item is done, when a track stops and when a phase ends. Each update carries the time from `date -u`.
- Adding or removing work changes the scope. The lead decides it and logs the call on the board. A builder reports such a need to the lead in its report.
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
