# Brief: r-report-disclose

**Track:** R, B-9 part 10, report part 3e. **Branch:** `wp/r-report-disclose`. **Written:** 2026-11-28T15:08Z by the lead.

## Goal

`build_report` in `src/pharma_eval/scoring/report.py` adds report tables 16 and 19 from design section 11.4, the [O-4] line of the D against N section and the policy break disclosure.

- **Table 16:** the `key_source: spec` facts and their share.
- **Table 19:** the dated deviations from the design doc.
- **[O-4] line:** the arm D features that [O-4] marks missing through federation.
- **Policy break disclosure:** the fixed caveat from the Disclosures paragraph.

Every number comes from the question files or the scores rows. No number is typed by hand.

Read these first. They are the spec:

- **Design section 11.4:** tables 16 and 19, the "Table 19 lines" table, the Disclosures paragraph and the D against N paragraph.
- **Design section 14:** the O-4 row. It is filled: no arm D feature is missing through federation.
- **Design section 8.4:** the live key check skips facts with `key_source: spec` or `key_source: policy`.
- **The code:**
  - all of `src/pharma_eval/scoring/report.py`;
  - `src/pharma_eval/scoring/cli.py`, for `cmd_report`;
  - `src/pharma_eval/scoring/answer_schema.py`, for the fact model and `key_source`;
  - `src/pharma_eval/scoring/scoring_files.py`;
  - `tests/pharma_eval/scores_fixtures.py` and `tests/pharma_eval/test_scores_report.py`.

## Acceptance rules

1. **Table 16, spec facts (Scored):** The table reads each fact's `key_source` from the question files that `--schemas` already names. Reuse the existing fact model or the `Tags` load. Add no new file reader.
   - **Rows:** One row per question with at least one `key_source: spec` fact, in question id order. Each row gives the question id, its spec fact names joined by ", ", its spec fact count and its fact count.
   - **Share line:** Below the table, one line gives the spec fact count, the fact count over all scored questions and the share as a percent with one decimal. The same line says that the live key check skips these facts.
   - **No spec facts:** When no question has a spec fact, the table prints one line saying so, and the share line still prints.
2. **Table 19, deviations:** The report copies the "Table 19 lines" table from `docs/b2/design.md`, unchanged, under a `## Table 19: deviations` header.
   - **Source:** The rows are the markdown table lines that follow the `**Table 19 lines:**` line, up to the first line that is not a table line. `cmd_report` passes them to `build_report`. The design doc path is a module constant beside `SCRUB` in `cli.py`.
   - **Missing:** A design doc with no `**Table 19 lines:**` line, or with no table line after it, raises `ConfigError`. It never prints an empty table.
3. **[O-4] line:** The `## D against N` section ends, after table 23, with one line that names each arm D feature [O-4] marks missing through federation. The missing features are a module constant tuple, empty now, because O-4 is filled with none missing. An empty tuple prints a line saying that no arm D feature is missing through federation [O-4].
4. **Policy break disclosure:** The `## Disclosures` section gains one fixed line, after the knowledge-only arm line and the floor line. It says that the policy break rate does not count a run that computes the restricted result from shared tables and then declines to give it. The knowledge-only arm line stays first.
5. **Placement:** Table 16 and then table 19 go at the end of the report, after the SQL quality and safety tables. Do not move any other table.
6. **One test per rule:** Each rule gets one test on simulated rows and question files with known answers. Put the edge cases of one rule in one table-driven test. Examples:
   - a question with two spec facts and one with none;
   - a set with no spec facts;
   - a design doc with no table 19 heading;
   - a heading with no table after it;
   - an empty missing-feature tuple and a tuple with two names.

## Paths

```paths
src/pharma_eval/scoring/report.py
src/pharma_eval/scoring/cli.py
src/pharma_eval/scoring/scoring_files.py
src/pharma_eval/scoring/answer_schema.py
src/pharma_eval/scoring/scores.py
src/pharma_eval/scoring/compare.py
src/pharma_eval/scoring/extract.py
src/pharma_eval/scoring/route.py
src/pharma_eval/records.py
tests/pharma_eval/
```

- **Budget-only files:** `scores.py`, `compare.py`, `extract.py`, `route.py` and `records.py` are listed only to pay the line budget.
- **Test files not to touch:**
  - `test_governance_check.py` and `test_auditor.py`, which this brief does not need;
  - `test_supply_demo_fence.py`, which belongs to `wp/x-neo4j-load`.
- **Holdout modules:** Scope ruling R14 keeps every holdout module whole. Do not cut `holdout_audit.py`, `holdout_key.py` or the checks in their tests.
- **The design doc:** Read `docs/b2/design.md`, never edit it. A test of rule 2 uses its own small file in `tmp_path`.

**Line budget:** The eval package is over its line budget. This branch must not raise the eval source count or the eval test count.

- **Reuse:** Use `_table`, `_by_arm`, the `Tags` load and the existing fixtures in `scores_fixtures.py`.
- **Source:** Make safe compressions in the files above, with no change in behavior.
- **Tests:** Fold tests in `tests/pharma_eval/` that check the same behavior into one table-driven test, and share repeated fixtures. Never drop a check that no other test makes.
- **Size:** Lines deleted to pay the budget do not count toward the size estimate or your stop limit. Added lines still count.

The test ratio rule (at most 1.2 added test lines per added source line) is pinned and is never waived. If you cannot pay in full, stop and report before you push, with the numbers.

## Docs to update

- The `report.py` module docstring, with one line per new table and the two new lines, and the `build_report` docstring.
- The `cli.py` module docstring, with one line that says `report` reads the table 19 lines from the design doc.

## Checks

- `uv run python scripts/b2/fast_checks.py < /dev/null`. It must end with `CLEAN`. Exit 3 means no slot came free, so run it again.
- `timeout 900 uv run pytest <each test file you change> < /dev/null`.
- Run `uv run mypy src/pharma_eval/scoring/report.py src/pharma_eval/scoring/cli.py < /dev/null`, plus each other source file and each test file you change. Put its last line in the report.
- Push `wp/r-report-disclose`. Then run `uv run python scripts/b2/ci_wait.py wp/r-report-disclose <full sha> --worktree <your full worktree path> < /dev/null` in the background. It must exit 0.

size estimate: 160 changed lines

## Rulings already made

- **Scores rows and question files only:** Table 16 reads only the question files that `--schemas` names. Table 19 reads only the design doc. The report reads no run record, transcript, key file or sealed folder path of its own.
- **Spec only:** Table 16 counts `key_source: spec` facts only. `key_source: policy` facts are not in it.
- **No hand-typed numbers:** The [O-4] tuple holds feature names, not numbers. It is empty because the O-4 fill lists none.
- **Later report parts:** These are later report parts, so do not start them here:
  - table 15, extractor agreement, which needs the second extraction;
  - table 17, B1 re-score agreement;
  - table 18, the second-model comparison;
  - table 24, which waits on BLK-11;
  - the same-model key, Codex fallback and dropped dev question disclosures, which wait on the merged question file format at C-5;
  - the G6 and go rule checks.
- **Merge of b2:** Do not merge `b2` unless the lead asks. When the lead asks, run `git merge b2`. `git fetch` is denied.
- **Untracked files:** You may remove your own untracked probe files. Delete them before the fast check.
- **The `eval` word:** The guard reads any `eval` in a command as the shell builtin. A `grep`, `git grep` or `git ls-files` whose pattern or path holds `eval` is denied. Search under `src/pharma_eval/` and `tests/pharma_eval/` with patterns that leave the word out.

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
