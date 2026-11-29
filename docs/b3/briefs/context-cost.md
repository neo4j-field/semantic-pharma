# Brief: context-cost

Branch `op/b3-context-cost`. Track: Phase 3, backlog 28: metrics 1 and 2 of the plan's "Context and cost, offline" section. The lead wrote this brief at 2026-11-29T17:28Z. It is one of the four branches olliz's raise covers. At 18:09Z, on toq's word to start approved work while olliz's merge go is pending, the builder starts before `eval-budget-2` merges. See Budget.

## Goal

The report gains Table 25, "context and cost". The table is built from each run's raw log, which the runner writes to `raw/<run_id>.jsonl`. It shows, per arm, the peak context tokens per run and the characters each tool returned, split into metadata and data. It also shows the cost per run, split into cache write, cache read and output. Then it gives the paired D - W, N - W and D - N cost gaps with 95% ranges, reusing the report's existing bootstrap.

## Raw-log format

`src/pharma_eval/agent/loop.py` and `runner.py` write these events, one JSON object per line:

- **`model` events:** Each has `usage`, a dict with the keys `input`, `output`, `cache_read` and `cache_write`, as `Usage.as_dict()` writes them.
- **`tool` events:** Each has `tool`, the tool name, and `result_chars`.
- **The `end` event:** There is one per run. Its `usage` is the run's summed usage, in the same four keys.
- **Repr-string usage:** Some older records store `usage` as the Python repr string of that dict, such as `"{'input': 10, 'output': 5, 'cache_read': 0, 'cache_write': 3}"`.

## Acceptance rules

1. **Raw-log reader:** A new module, `src/pharma_eval/scoring/context.py`, reads one run's raw log into a frozen dataclass, `RunContext`.
   - **Usage model:** The usage is a Pydantic model with the four integer fields. A `mode="before"` validator accepts a dict, or a repr string that it turns into a dict with `ast.literal_eval`, and Pydantic then validates the result.
   - **Bad usage:** Anything else, or a string that does not read as a dict of four integers, raises `ConfigError` and names the run.
   - **Recorded fixtures:** Two raw logs and their `runs.jsonl` go under `tests/fixtures/scoring/context/`. Use the event shapes above. One log stores dict usage, and the other stores repr strings. Make them small and synthetic, with made-up question IDs such as `QX1` and no real question text. A test reads both and gets the expected `RunContext` from each.
2. **Peak context and characters:**
   - **Peak context:** Peak context tokens are the largest `input + cache_read + cache_write` over a run's `model` events.
   - **Characters:** `result_chars` is summed per tool name. `run_sql` counts as data, and every other tool counts as metadata. That is the rule daz's B2 analysis used.
   - **Test:** One table-driven test covers a run with no tool calls, a run with only `run_sql`, and a run with both kinds of tool.
3. **Cost from tokens, at the run's own model price:**
   - **Price:** Cost comes from the `end` event's usage times the price table for the run record's `model`. Each price is per million tokens. The run's total cost also includes the uncached input part.
   - **Price tables:** These come from each `harness.yaml` under the config dir, keyed by its `model`: `eval/config/harness.yaml` and `eval/config/*/harness.yaml`. Read them with the existing `load_harness_config`.
   - **Recorded cost not used:** The record's `cost_usd` is never used, so a non-Opus run priced at Opus rates is recomputed.
   - **Missing price table:** A run whose model has no table raises `ConfigError`, naming the model.
   - **Test:** A `claude-sonnet-5-5` fixture run whose `cost_usd` was priced at Opus rates gets Sonnet's price. Its cost parts match a hand-worked sum.
4. **Table 25 in the report:** `report.table_25(d, rows, prices)` returns the lines of Table 25, and `cmd_report` adds them to the report's tail.
   - **Inputs:** The function reads the latest run records with `scoring_files.runs(d)`. It joins them to `rows`, the `scores.csv` rows, by `run_id`. A row with no record or no raw log raises `ConfigError`.
   - **Per-arm table:** One row per arm, in the `Arm` order. The columns are runs, mean peak context tokens, mean metadata chars, mean data chars, mean cost for cache write, cache read and output, and mean total cost.
   - **By-tool table:** A second table gives the mean result chars per run, by arm and tool.
   - **Cost gaps:** A third table gives the paired cost gaps for each pair in `COMPARISONS`, D - W, N - W and D - N. Each pair uses `_question_means(rows, value)`, with `value` reading the run's total cost, then `_boots` and `_estimate`. There is no new bootstrap. Each row's cell has the same `mean [95 percent range]` form as Table 2.
   - **Disclosure:** One line above the tables says that the costs are token counts times the runner's price table for each run's model, not billed cost. It also says that in B2, Databricks billed Opus tokens at 1.651 times those prices, per `docs/b3/b2-diagnosis.md`.
   - **Test:** A report test over the fixtures checks the per-arm cells, one by-tool cell and the three gap names with their means.
5. **Docs:** Add Table 25, its columns, the metadata and data rule, and the cost disclosure to the report section of `docs/evaluation.md`. Add one Table 25 line to the module docstring of `report.py`.

## Paths

```paths
src/pharma_eval/scoring/context.py
src/pharma_eval/scoring/report.py
src/pharma_eval/scoring/cli.py
tests/fixtures/scoring/context/
```

The matching `tests/pharma_eval/` files are added for you: a new `test_context.py`, plus `test_scores_report.py` and `test_scoring_cli.py` if a test there needs Table 25.

## Docs

- `docs/evaluation.md`: Table 25, as in rule 5.

## Checks

- `timeout 600 uv run pytest tests/pharma_eval/test_context.py tests/pharma_eval/test_scores_report.py tests/pharma_eval/test_scoring_cli.py < /dev/null`.
- `uv run mypy src/pharma_eval/scoring/context.py src/pharma_eval/scoring/report.py src/pharma_eval/scoring/cli.py < /dev/null`. Branch checks do not type-check `src/pharma_eval` outside the kit folders, so put its last line in your report.
- The fast check, `uv run python scripts/b2/fast_checks.py < /dev/null`, must say CLEAN. Exit 3 means no slot came free, so run it again.
- Push `op/b3-context-cost` with `git push origin op/b3-context-cost`. Then run `uv run python scripts/b2/ci_wait.py op/b3-context-cost <full tip SHA> --worktree <your worktree> < /dev/null` in the background.

## Budget

`eval` is inside olliz's four-branch raise, `(8557, 7922)`, and this branch's estimate is part of it. Never move code into `scripts/` to dodge the budget.
- **Before the raise is on `b3`:** Your base may still hold the old budget, `(8330, 7790)`. If the fast check fails only on the `eval` budget, and your counts are inside `(8557, 7922)`, commit, do not push, and report the counts. The lead asks you to `git merge b3` once `eval-budget-2` merges, and then you run the checks and push.
- **Over the raise:** If your counts pass `(8557, 7922)`, cut lines.

size estimate: 290 changed lines, +140 source and +150 test lines net, plus the fixture files.

## Rulings already made

- **Price per model:** Cost always comes from tokens and the model's own price table. This is simpler than detecting an Opus-priced record, and it meets the plan's recompute rule.
- **Data tools:** Only `run_sql` counts as data, as in daz's reference analysis. Genie's result counts as metadata. The table shows per-tool chars, so a reader can split it another way.
- **Not in this branch:** Metrics 7, 5 and 6 go in `context-ratios`, and metrics 3, 4 and 8 go in `context-precision`. Add no ratio, wasted-work, consistency, platform-cost or precision rows here.
- **No B2 data:** Builders never get B2 records or results. The lead runs the new table on the archived B2 records after the merge.
- **Merging b3:** Do not `git merge b3` unless the lead asks. `git fetch` is denied, so a merge always uses the local ref: `git merge b3`.

## Key requirements

- **Keep the plan current:** Only the lead edits the plan, `docs/plans/b3-plan.md`, so never edit it. If the work needs more or less than this brief says, stop and say so in your report, because that changes the scope.
- **Keep the implementation simple and in scope:** This brief is the whole scope. Write the least code that meets its acceptance rules. Give each acceptance rule one test, and put the edge cases of one rule in one table-driven test. Add no option, flag, setting or process code this brief does not name. Write the failing tests first and commit them before the code.

## Hard limits

- **Offline only:** No live calls, paid calls, deploys, grants, Genie use, warehouse use, AI Gateway calls, Codex calls or Aura resets.
- **Secrets:** Never read or name `.env`, `.envrc`, `~/.databrickscfg`, `$PHARMA_SECRETS_DIR` or `~/.config/semantic-pharma`.
- **Tests:** No Docker tests, because the full suite runs in CI. Keep the load light, and run only the test files named above.
- **B2 and MAIN:** Never write to, commit in, or run git or tmux against the B2 tree, the main checkout, `main`, `b2`, `b2-start` or the B2 sessions. Never read B2's sealed folder, question files, answer keys or run records, the B3 sealed area, or `semantic-pharma-b3-scratch/`.
- **Data:** Never write under `data/`.
- **Git:** Never write under `.git/info`, change shared git config or start a git gc. Never force-push, and push only `op/b3-context-cost`. Stage by path.
- **Warehouse:** `1ad956697a680c71` is never touched.
- **Guard:** The guard refuses a bare `eval` path argument, so use a full path. A denied command is a finding. Report it, and do not retry it another way.

## No stalls

- End every script or long command with `< /dev/null`. A stray prompt then gets end of input and exits.
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 900 uv run pytest tests/pharma_eval < /dev/null`. Exit code 124 means the run timed out. Report it.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- Run and probe scripts write one line per step to a log file in scratch. If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Poll GitHub at most once every 60 seconds. `ci_wait.py` already does.
