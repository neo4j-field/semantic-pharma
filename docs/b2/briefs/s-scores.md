# Brief: s-scores

**Track:** S, step B-7 of proposal section 9, part 3: the route score, the extract command and the new scores. **Branch:** `wp/s-scores`. **Written:** 2026-11-28T06:27:19Z by the lead.

## Goal

Turn the extractor library and `score_run` into the two commands a section end runs: `pharma-score extract` and `pharma-score scores`. Add the route score of design section 9.4. Pay for it by deleting the B1 grade-and-cap path. `scores` no longer reads `grades.jsonl`, the answer key or `sql_cap`.

The B1 answer schemas (B-6) are the next Track S branch, `s-b1-schemas`. That branch is data only. So this branch adds the one model change it needs: a fact may name a second accepted key. The O-27 manifest field and the O-28 second-model sample wait until `wp/r-bench-run` merges, because that branch owns `agent/manifest.py`.

Read these first. They are the spec:

- `docs/b2/design.md` section 6 "Route key format", section 9 "Scoring" (9.1 to 9.5 and 9.7) and section 10 (10.1 classes F1, F3, F7 and 10.2 E1 to E3).
- `src/pharma_eval/scoring/compare.py`, `answer_schema.py`, `extract.py`, `scores.py`, `cli.py`, `scoring_files.py` and `sql_facts.py`.
- `src/pharma_eval/records.py` for `RunRecord`, `ExecutedStatement` and `SCORES_COLUMNS`.
- The certified query files `semantic/shared/certified/*.sql` and the UC functions in `semantic/databricks/sql/60_functions.sql`. Read them, never edit them.
- For the old extract-like command shape (`--max-calls`, model from `harness.yaml`, one row per run written as it goes): `git show 8bf83888df9dee5496c917c4ccc943f1031a447d:src/pharma_eval/scoring/cli.py`, the deleted `cmd_grade` and `_messages_client`.

## Acceptance rules

1. **Schema folder:** `extract` and `scores` take `--schemas <folder>`, which holds one `<question id>.yaml` per question, in the layout of design section 6 and the `AnswerSchema` model. It replaces `--key` and `--holdout-key` on these two commands. A run whose question has no file stops the command before any call or write, with a `ConfigError` that names the run and question ids only. The route key is read from the same file into a frozen `RouteKey` model in the new `src/pharma_eval/scoring/route.py`. A file with no `route_key` gets no route score.
2. **Second reading:** A `Fact` may carry `also: <KeyValue>`, a second accepted key for a B1 rule that accepts two readings (design 9.7). `fact_holds` holds when either key matches at the fact's tolerance. Add the rows to the existing `fact_holds` table test. In the same table, fix the reviewer's finding that an exact scalar number compares as text: a number value holds against a number key by value, so `4217.0` holds against `4217`.
3. **Extract command:** `pharma-score extract --results-dir <d> --schemas <folder> --max-calls N` runs `Extractor.extract` on each latest run that has a final answer and no `extract.jsonl` row. It skips infra-failed runs and F3 context-too-long runs. It stops before the first call when more runs need a call than `--max-calls` allows. The model and gateway come from `harness.yaml`, as the deleted `_messages_client` did, with no new setting. The scrubber uses the run's resources, through `_run_resources` and `Scrubber.for_resources`. It writes one `extract.jsonl` row per run as it goes: the run id, the values by fact name, the failed quote names, the call count, the usage and the model id. An E1 failure leaves the run with no row and goes on to the next run. The command then exits with the infra exit code, so a rerun extracts only the runs with no row. Test: one table over a fake client, with rows for a new run, a run that already has a row, an E1 run, an infra run and the max-calls stop.
4. **Route score:** `route_score(route_key, statements, genie_missing) -> RouteScore` in `route.py`, per design 9.4. Tables read come from `sqlglot`. Reuse the statement parse in `compare.py` rather than adding a second one. A statement is a certified query use when its normalized tree equals a certified `.sql` file's tree, with each parameter matching any literal. A call to the UC function of that file is also a use. A use counts as a read of the file's tables. Route recall is the share of the tables of record read, or `None` when the key lists none (S7). Decoy use is true when any decoy table was read. The crossing label follows the 9.4 order exactly. "unknown" comes first, when `genie_missing` is true. Test: one table that includes design 9.5 test 4, a stale copy that fails the decoy check and a log with every table of record that gets full recall, plus one row per crossing label.
5. **Genie SQL:** The run's statements are every statement the agent wrote plus the SQL Genie reported. The harness's `describe_table` samples are left out, as `sql_facts._reads` does today. `genie_missing` is true when the record shows a Genie call that reported no SQL. That run's route columns are empty, and its crossing label is "unknown" (design 10.1 F7). Put these rows in the rule 4 table.
6. **Scores:** `pharma-score scores --results-dir <d> --schemas <folder>` writes `scores.csv` from `runs.jsonl`, `extract.jsonl` and `audit.jsonl` with no model call.
   - Each scored run gets `score_run` and `route_score`.
   - `score` is the old 0, 0.5 or 1 score, and `verdict` comes from `VERDICTS`, so `report.py` reads the file as today.
   - New columns: `fact_score`, `strict`, `policy_break`, `over_refusal`, `lookups` (a count), `failed_quotes` (a count), `route_recall`, `decoy_use` and `crossing`.
   - `grader_score`, `sql_cap` and `sql_cap_reason` go.
   - An infra-failed run scores 0 on strict, fact and old score and keeps the `infra_error` verdict (design 10.1 F1).
   - A context-too-long run scores 0 on every score, with no extraction (F3).
   - A completed run with no `extract.jsonl` row stops `scores` with a `ConfigError` that names the run ids. A missing extraction never scores 0 (10.2 E1).
   - No column holds a table name, a key or a value.
   Test: one table over the run kinds.
7. **Old path gone:** Delete `sql_facts.py` whole, with `SqlCap`, `SqlCapKey`, `sql_cap`, `sql_reads_table` and `SQL_CAP`, if nothing outside the deleted path calls them. Also delete `ScoreInputs`, the grades merge in `scores.py`, and `_require_grades`, `_require_key_entries` and `_require_holdout_match` in `cli.py` if only `scores` called them. Delete the tests of what goes, and rewrite each kept test that fed `grades.jsonl` to feed `extract.jsonl`. No caller of a deleted name may remain in `src/`, `tests/` or `scripts/` outside `scripts/runs/`.

## Paths

```paths
src/pharma_eval/scoring/route.py
src/pharma_eval/scoring/answer_schema.py
src/pharma_eval/scoring/compare.py
src/pharma_eval/scoring/extract.py
src/pharma_eval/scoring/scores.py
src/pharma_eval/scoring/cli.py
src/pharma_eval/scoring/scoring_files.py
src/pharma_eval/scoring/sql_facts.py
src/pharma_eval/records.py
```

**Tests:** Tests go in `tests/pharma_eval/test_route.py` (new) and in these existing files only: `test_compare.py`, `test_extract.py`, `test_run_facts.py`, `test_scores_report.py`, `test_scoring_cli.py`, `test_holdout_redaction.py` and `test_llm_gateway_cli.py`. Two more, by the lead's ruling at 2026-11-28T06:31Z: `test_sql_facts.py`, which goes whole under rule 7, and `test_holdout_audit.py`. In that file change only the fixture: `_batch` writes `extract.jsonl` and calls the new `write_scores`, and the four `sql_cap_reason` edits move to a column that still exists. Its holdout tests keep what they check.

**Owned by other open branches:**
- `wp/r-bench-run` owns every other file in `tests/pharma_eval/`, among them `scores_fixtures.py`, and `src/pharma_eval/agent/`.
- `wp/l-metadata-graph` owns `test_tools.py`.

If a change here breaks a test in a file you may not touch, stop and report it. Do not edit that file.

**What else stays untouched:**
- `records.py`: change only `SCORES_COLUMNS`.
- `holdout_audit.py`, `report.py`, `auditor.py`, `audit_*.py` and `pyproject.toml` stay as they are. The operator has a scope change for the holdout split pending, so holdout code waits.
- `scripts/runs/benchmark-phase.sh` stays, as for s-extract.

## Line budget

The eval package is over its budget. This branch must end with eval source and eval tests each at or below the merge base count. Tests may add at most 1.2 lines per added source line. The deletions in rule 7, which cover all of `sql_facts.py` and the grades path, are well over the new code. Report the source and test counts before and after.

size estimate: 750 changed lines (at most about 400 added; the deletions in rule 7 are not capped)

## Docs to update

- The module docstrings of `route.py`, `cli.py`, `scores.py`, `compare.py` and `answer_schema.py`.
- The `cli.py` usage lines gain `extract` and the new `scores` options.
- No docs under `docs/`.

## Checks

- `uv run python scripts/b2/fast_checks.py < /dev/null`. It must end with `CLEAN`. Exit 3 means no slot came free, so run it again.
- Push `wp/s-scores` and run `uv run python scripts/b2/ci_wait.py wp/s-scores <full sha> --worktree <your worktree> < /dev/null` in the background. It must exit 0.

## Rulings already made

- **Two commands:** Extraction is its own command, so the scorer reruns only unscored runs (10.2) and `scores` never calls a model. The section loop in a later R branch calls both.
- **Options:**
  - `--schemas` replaces the key options on `extract` and `scores`.
  - `--max-calls` is the spend guard the old grade command had.
  - `--config-dir` reads `harness.yaml`.
  - There are no other new options.
- **Model:** The extractor model is `harness.yaml` `llm.endpoint`. Each `extract.jsonl` row records the model id until the manifest pins it (O-27).
- **Parameters:** A certified file's parameter matches any literal in the same place. That is how "with its parameters bound" is read.
- **Catalogs:** `pharma_demo.*` is Databricks and `supply_demo.*` is Fabric, as design section 6 names them.
- **No live call:** Tests use the existing scripted fake LLM and recorded run records.
- **Probe files:** A builder may make probe files in its own worktree, but it deletes them before the fast check.
- **b2 merges:** Merge `b2` only when the lead asks.

## Key requirements

### Keep the plan current

- Only the lead edits the plan. It holds the status of every phase.
- The lead updates the plan when a phase starts, when a checklist item is done, when a track stops and when a phase ends. Each update carries the time from `date -u`.
- Adding or removing work changes the scope, so it goes to `docs/b2/blocked.md`, not into the plan. A builder reports such a need to the lead in its report.
- The lead does not start the next phase until the plan shows the current one Complete or Blocked.

### Keep the implementation simple and in scope

- The proposal's section 6 list and section 9 steps are the whole scope. An idea outside them goes in your report as a follow-up, and the lead puts it under "Later" in the audit log.
- Write the least code that meets the acceptance rules above. A maintained library or stock tool beats hand-written code.
- Each acceptance rule gets one test. Edge cases of one rule go in one table-driven test. A review fix extends an existing test.
- Add no option, flag, setting, abstraction or process that the plan does not name.

## No stalls

- End every script or long command with `< /dev/null`. A stray prompt then gets end of input and exits.
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 900 uv run pytest tests/pharma_eval/test_route.py < /dev/null`. Exit code 124 means the run timed out. Report it.
- The full suite runs only in CI. Run only the test files you change locally.
- `ci_wait.py` has its own deadline. Run it in the background with no `timeout`.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Do not end your turn while a fast check or `ci_wait.py` you started is still running. Wait for its notice, then send the final report.
