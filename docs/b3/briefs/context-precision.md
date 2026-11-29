# Brief: context-precision

Branch `op/b3-context-precision`. Track: Phase 3, backlog 30, 31 and 32. This branch covers metrics 3, 4 and 8 of the plan's "Context and cost, offline" section. The lead wrote this brief at 2026-11-29T17:38Z. It starts only after `context-ratios` merges, because it builds on `context.py` and Table 25 and owns the same files. It is the last of the four branches olliz's `eval` raise covers.

## Goal

- **Metric 3:** Table 25 shows the platform cost that run records hold. It names each cost that no record holds as not measured.
- **Metric 4:** Table 25 shows metadata precision per arm: the share of tables in a run's context that its SQL then read.
- **Metric 8:** Table 18, the existing second-model side comparison, adds cost and peak context for both models.

## Inputs, from structured fields only

- **Transcripts:** `transcripts/<run_id>.json` holds `tool_calls`. Each call has `step`, `name`, `input` and `envelope`, the full C3 envelope whose `result` is the tool's structured result. Read a transcript with the existing `auditor.load_transcript`.
- **Context tables:** Each arm's context tables come from structured fields only:
  - **N:** the `table` field of each entry in `envelope["result"]["tables"]` of every `get_context` call;
  - **D:** `input["object"]` of every `uc_describe` call with no error;
  - **W:** `input["table"]` of every `describe_table` call with no error.
- **SQL tables:** These are the tables each agent-written `executed_sql` statement reads, from the existing `route._reads`. That function already uses `sqlglot`. It also maps a certified query and a metric view to their source tables.
- **Platform cost:** `RunRecord.compute_usd` is the only platform cost field a record has.

## Acceptance rules

1. **Platform cost (metric 3):**
   - **Recorded cost:** Table 25 gains a platform cost part with one row per arm. Each row gives the number of runs whose `compute_usd` is set, and the mean over those runs.
   - **No recorded cost:** An arm with no such run shows `not measured`.
   - **Not-measured line:** One line under the part names Genie, Aura and layer upkeep as not measured, because no record field holds them.
   - **Test:** One table-driven test covers an arm with `compute_usd` set and an arm whose records all have `None`.
2. **Metadata precision (metric 4):**
   - **Precision:** A run's precision is the number of its context tables that its SQL read, divided by the number of its context tables.
   - **Names:** Both sides are compared as casefolded `catalog.schema.table` names. Map a context name through the same metric view sources that `route` uses for SQL. Reuse the `route` helpers; add no second SQL parser and no regex over result text.
   - **Bad names:** A context name with fewer than three parts raises `ConfigError` and names the run.
   - **Per-arm row:** For each arm, Table 25 gives the runs with at least one context table, and their mean precision. A run with no context table is left out, and its count is shown.
   - **Test:** One table-driven test over synthetic transcripts covers these cases:
     - an N run whose SQL reads some of its `get_context` tables;
     - a D run that describes a metric view and reads its source table;
     - a W run with no `describe_table` call;
     - a run whose SQL reads none of its context tables.
3. **Small model against large (metric 8):**
   - **Columns:** Table 18 adds four columns: mean cost per run and mean peak context tokens, each for the second model and for the main model on the same questions. Both come from `context.py`. Each folder is priced at its own runs' model.
   - **Missing folder:** Table 18 still prints `NO_C12` when there is no `c12` folder.
   - **Test:** The existing Table 18 test, over a two-folder fixture, checks the new cells.
4. **Docs:** Add the platform cost part and the precision part, each with its definition, to Table 25 in the report section of `docs/evaluation.md`. Also add the four new Table 18 columns there.

## Paths

```paths
src/pharma_eval/scoring/context.py
src/pharma_eval/scoring/report.py
tests/fixtures/scoring/context/
```

The matching `tests/pharma_eval/` files are added for you: `test_context.py` and `test_scores_report.py`.

## Docs

- `docs/evaluation.md`: Tables 25 and 18, as in rule 4.

## Checks

- `timeout 600 uv run pytest tests/pharma_eval/test_context.py tests/pharma_eval/test_scores_report.py < /dev/null`.
- `uv run mypy src/pharma_eval/scoring/context.py src/pharma_eval/scoring/report.py < /dev/null`. Branch checks do not type-check `src/pharma_eval` outside the kit folders, so put its last line in your report.
- The fast check, `uv run python scripts/b2/fast_checks.py < /dev/null`, must say CLEAN. Exit 3 means no slot came free, so run it again.
- Push `op/b3-context-precision` with `git push origin op/b3-context-precision`. Then run `uv run python scripts/b2/ci_wait.py op/b3-context-precision <full tip SHA> --worktree <your worktree> < /dev/null` in the background.

## Budget

`eval` is inside olliz's four-branch raise, and this branch's estimate is part of it. This is the last branch, so the headroom is small. `eval` is `(8557, 7922)` on `b3`.
- **Source over:** If the fast check fails on the `eval` source budget, cut source lines. If it still does not fit, stop and report.
- **Tests over:** If it fails on the `eval` tests budget, do not cut test lines to fit. That is toq's ruling of 18:10Z. Commit, do not push, and report the fast check numbers. The lead sends them to toq for olliz's ruling. Never move code into `scripts/` to dodge the budget.

size estimate: 280 changed lines, +130 source and +150 test lines net, plus the fixture files.

## Rulings already made

- **Structured source for metric 4:** One exists for every arm, so metric 4 is built here and is not a board design question. The sources are N's `get_context` tables, D's `uc_describe` objects and W's `describe_table` tables.
- **What is left out of metric 4:** W's `list_tables` lists every table, so it does not count as context. Genie's answers are left out of D's context too.
- **Metric 8:** This extends Table 18 and adds no new table. Labelling a folder as the C-12 five-question set is the lead's job in `docs/b3/b2-diagnosis.md`, so the code adds no label.
- **Metric 3:** Live billing numbers stay out of the code. The lead cites them in the diagnosis.
- **Fixtures:** These are synthetic transcripts and raw logs only. Use made-up question IDs and `"question": "synthetic"`, with no real question text.
- **No B2 data:** Builders never get B2 records, results or the Haiku copy. The lead runs the new parts on the archived records after the merge.
- **Merging b3:** Do not `git merge b3` unless the lead asks. `git fetch` is denied, so a merge always uses the local ref: `git merge b3`.

## Key requirements

- **Keep the plan current:** Only the lead edits the plan, `docs/plans/b3-plan.md`, so never edit it. If the work needs more or less than this brief says, stop and say so in your report, because that changes the scope.
- **Keep the implementation simple and in scope:** This brief is the whole scope. Write the least code that meets its acceptance rules. Give each acceptance rule one test, and put the edge cases of one rule in one table-driven test. Add no option, flag, setting or process code this brief does not name. Write the failing tests first and commit them before the code.

## Hard limits

- **Offline only:** No live calls, paid calls, deploys, grants, Genie use, warehouse use, AI Gateway calls, Codex calls or Aura resets.
- **Secrets:** Never read or name `.env`, `.envrc`, `~/.databrickscfg`, `$PHARMA_SECRETS_DIR` or `~/.config/semantic-pharma`.
- **Tests:** No Docker tests, because the full suite runs in CI. Keep the load light, and run only the test files named above.
- **B2 and main:** Never write to, commit in, or run git or tmux against the B2 tree, the main checkout, `main`, `b2`, `b2-start` or the B2 sessions. Never read B2's sealed folder, question files, answer keys or run records, the B3 sealed area, or `semantic-pharma-b3-scratch/`.
- **Data:** Never write under `data/`.
- **Git:** Never write under `.git/info`, change shared git config or start a git gc. Never force-push, and push only `op/b3-context-precision`. Stage by path.
- **Warehouse:** `1ad956697a680c71` is never touched.
- **Guard:** The guard refuses a bare `eval` path argument, so use a full path. A denied command is a finding. Report it, and do not retry it another way.

## No stalls

- End every script or long command with `< /dev/null`. A stray prompt then gets end of input and exits.
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 900 uv run pytest tests/pharma_eval < /dev/null`. Exit code 124 means the run timed out. Report it.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- Run and probe scripts write one line per step to a log file in scratch. If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Poll GitHub at most once every 60 seconds. `ci_wait.py` already does.
