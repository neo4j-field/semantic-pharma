# Brief: r-report-layer

**Track:** R, B-9 part 9, report part 3d. **Branch:** `wp/r-report-layer`. **Written:** 2026-11-28T13:35Z by the lead.

## Goal

`build_report` in `src/pharma_eval/scoring/report.py` adds report tables 7, 22 and 23 from design section 11.4.

- **Table 7:** cost and time per fully right answer.
- **Table 22:** layer use.
- **Table 23:** the Genie split.

The run record and scores.csv gain only the fields these tables need, and the runner fills them. Every table number comes from the scores rows. No number is typed by hand. The branch also adds the two test rows that the `r-report-failures` round 2 review asked for.

Read these first. They are the spec:

- **Design section 11.1:** the cost rule, tokens, Genie work, layer use, the data call and the Genie split.
- **Design section 11.4:** tables 7, 22 and 23.
- **Design section 14:** the O-29 fill. Genie's own spend is not visible, so arm D's cost leaves it out and table 7 says so.
- **The code:**
  - `src/pharma_eval/agent/loop.py`: `AgentRun`, `ToolCallLog`, `Usage` and the per-call `elapsed_s`;
  - `src/pharma_eval/agent/runner.py:240-290`: the record build;
  - `src/pharma_eval/agent/cost.py`;
  - `src/pharma_eval/records.py`;
  - `src/pharma_eval/scoring/scores.py`;
  - `src/pharma_eval/scoring/route.py`, for `sql_use` and the certified query use;
  - all of `src/pharma_eval/scoring/report.py`;
  - `tests/pharma_eval/scores_fixtures.py`.

## Acceptance rules

1. **Record fields:** `RunRecord` gains the fewest fields the three tables need. Each field has a default, so a record written before the field existed still reads. `runner.py` fills each field from the `AgentRun`. Each field gets a scores column of the same name, filled the way the other `RunRecord` columns are. The fields cover these facts:
   - **Tokens:** the run's cached input tokens and its uncached input tokens. Cached means `cache_read_input_tokens`. Uncached means `input_tokens` plus `cache_creation_input_tokens`.
   - **Genie latency:** the summed time of the run's `genie_ask` calls, in seconds.
   - **Layer calls:** the run's layer tool calls, as the layer call rule below defines them.
   - **First data call:** the model turn of the run's first data call, as the data call rule below defines it. A run with no data call leaves the field empty.
2. **Layer call rule:** These count as layer tool calls, from design 11.1:
   - **Arm N:** `get_context` calls, plus certified query uses, with the certified query use defined as in `route.py`.
   - **Arm D:** `genie_ask` calls, `uc_describe` calls and UC function calls. A UC function call is a tool whose name starts with `uc_`, other than `uc_describe`.
   - **Arm W:** none. Table 22 has no W row.
3. **Data call rule:** From design 11.1, a data call is a tool call that reads source rows.
   - **A `run_sql` call is a data call** when it sent at least one agent-written statement that is not a metadata statement. Reuse the metadata test that `first_sql_ok` already uses. This covers arm N's certified query text run through `run_sql`.
   - **On arm D,** a `genie_ask` call and a UC function call are data calls too.
   - **These are never data calls:** `list_tables`, `describe_table`, `get_context` and `uc_describe`.
4. **Table 7, cost and time per fully right answer (Scored):** The table has one row per arm.
   - **Per run:** the mean cost per run, under the cost rule of design 11.1. That is `cost_usd` plus `compute_usd`, the same as the existing `cost per run` measure.
   - **Per fully right answer:** the cost per fully right answer, which is the arm's summed cost over its runs with strict 1. The time per fully right answer is built the same way from `latency_s`. An arm with no strict 1 run prints "none fully right" in both cells.
   - **Tokens:** the mean cached and uncached input tokens per run.
   - **Genie work:** the mean Genie calls and Genie latency per run, given on every arm. W and N show 0.
   - **Fixed and hidden costs:** Below the table, one fixed line says that platform fixed costs, Aura and the Databricks fixed cost, are not spread over runs. Then one fixed line per arm names the costs that arm can and cannot see. Arm D's line says that Genie's own spend is not visible and is left out (O-29).
5. **Table 22, layer use (Scored):** The table has one row each for arm D and arm N, in that order. Each row gives:
   - the mean layer tool calls per run;
   - the mean turns before the first data call, over the runs that made one. That is the first data call's turn minus 1;
   - the share of runs with no layer call.

   The table sits in the `## D against N` section, after table 21. It is descriptive, so it gets the existing outside-Holm wording.
6. **Table 23, Genie split (Scored):** Table 23 covers arm D only, with two rows. The first holds the runs with at least one `genie_ask` call, and the second the runs with none. Each row gives:
   - the run count;
   - the mean strict score;
   - the mean route recall, over the runs with a route score cell;
   - the mean cost per run.

   A group with no runs prints "no runs". The table goes in the `## D against N` section, after table 22, and is descriptive.
7. **Placement of table 7:** Table 7 goes right after table 6. Do not move any other table.
8. **Owed test rows from `r-report-failures`:** Add both rows to the existing table-driven drift test in `tests/pharma_eval/test_scores_report.py`. Leave the existing rows alone.
   - **No arm drifts:** A row with `_drift(dict(W=PAIRS, D=PAIRS, N=PAIRS))` expects no `LEARNING` line. This pins the "D excludes zero" part of the flag rule.
   - **Batch only:** A row with two sections that differ only by `batch` expects the table 12 header line. This pins the batch half of the section key. If the test helper needs a new argument for the batch, add the least one.
9. **One test per rule:** Each rule gets one test on simulated rows or runs with known answers. Put the edge cases of one rule in one table-driven test. Examples:
   - a pre-field record;
   - an arm with no fully right run;
   - a run with no data call;
   - a metadata-only `run_sql` call;
   - a D run with only `uc_describe`;
   - an empty Genie group.

   The runner rule is tested through the existing fake LLM and tool fixtures, not a live call.

## Paths

```paths
src/pharma_eval/records.py
src/pharma_eval/agent/runner.py
src/pharma_eval/agent/loop.py
src/pharma_eval/agent/cost.py
src/pharma_eval/scoring/report.py
src/pharma_eval/scoring/scores.py
src/pharma_eval/scoring/route.py
src/pharma_eval/scoring/cli.py
src/pharma_eval/scoring/compare.py
src/pharma_eval/scoring/extract.py
contracts/results.schema.json
tests/pharma_eval/
```

- **Contract file:** `contracts/results.schema.json` was added at 2026-11-28T14:21Z. It lists each new `RunRecord` and `ExecutedStatement` field as an optional property, the way `stop_reason` and `tool` are listed now. The existing tests in `tests/pharma_semantic_shared/test_results_schema.py` cover it, so the branch does not edit that test file.

- **Budget-only files:** `cli.py`, `compare.py` and `extract.py` are listed only to pay the line budget.
- **Test files not to touch:**
  - `test_governance_check.py` and `test_auditor.py`, which this brief does not need;
  - `test_supply_demo_fence.py`, which belongs to `wp/x-neo4j-load`.
- **Holdout modules:** Scope ruling R14 keeps every holdout module whole. Do not cut `holdout_audit.py`, `holdout_key.py` or the checks in their tests.

**Line budget:** The eval package is over its line budget. This branch must not raise the eval source count or the eval test count.

- **Reuse:** Use `_question_means`, `_mean`, `_ci`, `_by_arm`, `_table`, the grouped-table helper and the `MEASURES` cost lambda. Use `sql_use` and the certified test in `route.py` for rules 2 and 3.
- **Source:** Make safe compressions in the files above, with no change in behavior.
- **Tests:** Fold tests in `tests/pharma_eval/` that check the same behavior into one table-driven test, and share repeated fixtures. Never drop a check that no other test makes.
- **Size:** Lines deleted to pay the budget do not count toward the size estimate or your stop limit. Added lines still count.

The test ratio rule (at most 1.2 added test lines per added source line) is pinned and is never waived. If you cannot pay in full, stop and report before you push, with the numbers.

## Docs to update

- The `report.py` module docstring, with one line per new table, and the `build_report` docstring.
- The `scores.py` module docstring, with one line per new column.
- The `RunRecord` comments, with one line per new field.

## Checks

- `uv run python scripts/b2/fast_checks.py < /dev/null`. It must end with `CLEAN`. Exit 3 means no slot came free, so run it again.
- `timeout 900 uv run pytest <each test file you change> < /dev/null`.
- Run `uv run mypy src/pharma_eval/records.py src/pharma_eval/agent/runner.py src/pharma_eval/scoring/report.py src/pharma_eval/scoring/scores.py src/pharma_eval/scoring/route.py < /dev/null`, plus each test file you change. Put its last line in the report.
- Push `wp/r-report-layer`. Then run `uv run python scripts/b2/ci_wait.py wp/r-report-layer <full sha> --worktree <your full worktree path> < /dev/null` in the background. It must exit 0.

size estimate: 240 changed lines

## Rulings already made

- **Layer and data tool sets:** The sets in rules 2 and 3 follow design 11.1 word for word. Arm N's `get_reference`, `check_policy` and `trace_supply_exposure` are not layer calls or data calls in this branch. The lead logged that gap under Later.
- **Scores rows only in the report:** Every table number comes from the scores rows. The report does not read run records, transcripts or the auditor.
- **No new cost source:** Cost is `cost_usd` plus `compute_usd`. Fixed costs get a line with no number, because no number is typed by hand.
- **Later report parts:** These are later report parts, so do not start them here:
  - tables 15 to 19 and 24;
  - the [O-4] feature list;
  - the G6 and go rule checks.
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
