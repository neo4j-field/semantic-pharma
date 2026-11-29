# Brief: uc-context

Branch `op/b3-uc-context`. Track: Phase 4, the tuned arm D plan, fix 1, by plan rev 7. The user gave the go for the offline build, relayed by toq at about 17:12Z. Revision 2, 2026-11-29T17:16Z, follows olliz's seven-point checklist. **olliz reviews this brief before the builder starts.** olliz rules on the `semantic` budget in that review.

## Goal

Arm D gets one tool, `uc_get_context`. In one call it returns the Unity Catalog context for a set of objects: their comments, tags, column docs, join edges and the metric views in the same domain. In B2, D made 4.2 `describe_table` calls a run against N's 2.8, and took 7.5 turns against N's 5.8. The tool's purpose is to cut those turns.

The tool reads only what the deployed D layer already holds in UC, so it needs no layer change and no redeploy. It joins only a new tuned-D arm entry. Untuned arm D keeps exactly its B2 tools and prompt.

## Acceptance rules

1. **One call, many objects:** `uc_get_context` takes `objects`, an array of 1 to 8 full object names.
   - It runs one `SELECT` over `system.information_schema`. The `SELECT` reuses `describe_sql`'s row shape, with an `IN` list in place of one name.
   - It returns one `describe_result` per object, in input order.
   - A foreign catalog object also gets its table docs through the existing `docs_sql`, which adds one statement per foreign object.
   - A bad name, or a list outside 1 to 8, gives a C3 error envelope and runs no SQL.
2. **Join edges:** The result has a `joins` list.
   - It holds each foreign key whose two tables are both in `objects`, written as `"<table>.<column> = <table>.<column>"`.
   - The edges come from `information_schema.referential_constraints` and `key_column_usage`, in the same `SELECT`.
   - An object with no foreign key adds no edge.
3. **Metric views in the same domain:** The result has a `metric_views` list.
   - It names each metric view that carries a domain tag that one of the `objects` also carries, with its comment.
   - The names come from `information_schema.table_tags` and `tables`, in the same `SELECT`.
   - The domain tag key is the one `pages.domain_tag` writes.
   - A metric view that is itself in `objects` is not listed twice.
4. **No new knowledge:** The result holds only what the deployed D layer holds: UC comments, tags, metric view definitions and join paths. The tool adds no descriptive text of its own beyond fixed field names and the C3 envelope. The test proves this:
   - It compiles the repo's D layer with `compile_all`, the way `tests/pharma_semantic_databricks/conftest.py` does.
   - It builds the fake executor's rows only from that compiled output, meaning the comments, constraints, tags and metric views it emits.
   - It calls the tool on a set of objects and checks that every string value in the result is either one of those compiled strings or one of the requested object names.
5. **Registered for tuned D only:**
   - `uc_get_context` is in `ARM_D_FIXED_TOOL_SCHEMAS`, with its input schema and a description, and in `TOOL_NAMES`, so `tool_handler("uc_get_context")` serves it.
   - A new file, `eval/config/tuned-d/arms.yaml`, holds one `D` entry. That entry has the same prompt and tools as the `D` entry in `eval/config/arms.yaml`, plus `uc_get_context`.
   - `eval/config/arms.yaml` does not change.
   - A test loads both files with `load_arms_config`. It checks that the tuned entry's tools are the base entry's tools plus `uc_get_context`, in the same order.
   - The same test checks that the base file is byte-identical to `b3`: its sha256 matches a constant taken at the `b3` tip `0b9cb7d2`. It also checks that arm D's system prompt, rendered from the base file, matches a sha256 constant taken at the same tip.
6. **Typed output, existing client:**
   - The tool's result is built from a frozen dataclass, `UcContext`, with `objects`, `joins` and `metric_views`, then turned into the C3 `ToolResult`.
   - SQL runs only through the configured `SqlExecutor`, the harness Databricks backend that `uc_describe` already uses: `databricks-sql-connector` with Databricks SDK OAuth.
   - There is no new client and no new dependency.

## Paths

```paths
src/pharma_semantic/databricks/tools.py
src/pharma_semantic/shared/tool_contract.py
eval/config/tuned-d/arms.yaml
tests/pharma_semantic_databricks/test_tools.py
```

## Docs

- The module docstring of `tools.py` names the new tool in one sentence.

## Checks

- `timeout 600 uv run pytest tests/pharma_semantic_databricks/test_tools.py tests/pharma_semantic_neo4j/test_arm_neutral_text.py < /dev/null`.
- The fast check, `uv run python scripts/b2/fast_checks.py < /dev/null`, must say CLEAN. Exit 3 means no slot came free, so run it again. If the only failure is the `semantic` source budget, and olliz has not yet ruled on it, report that and stop. Do not touch `scripts/b2/fast_checks.py`.
- Push `op/b3-uc-context` with `git push origin op/b3-uc-context`. Then run `uv run python scripts/b2/ci_wait.py op/b3-uc-context <full tip SHA> --worktree <your worktree> < /dev/null` in the background.

## Budget

**Package:** All source lands in `semantic`, in `src/pharma_semantic/databricks/tools.py` and `src/pharma_semantic/shared/tool_contract.py`. The existing arm D UC handlers, `describe_sql`, `docs_sql` and `tool_handler`, all live there, and `pharma_eval.agent.arm_tools` only loads them. `src/pharma_eval/` does not change, and the tests go in `tests/pharma_semantic_databricks/`. So fix 1 adds no `eval` lines and stays outside olliz's four-branch `eval` raise. `eval/config/tuned-d/arms.yaml` is YAML outside `src/`, and no budget counts it.

**`semantic` today:** The budget is `(5100, 3450)`. The source count is about 11756, so the ratchet already fails any source rise. `("semantic", "tests")` only warns.

**Ruling needed from olliz, in the review message:** Allow +100 source lines in `semantic` for this branch only. The comment beside `BUDGETS["semantic"]` would name `uc-context` and the date, and the change would go through its own small branch, as `eval-budget-2` did.

size estimate: 215 changed lines.

| Part | Estimate | With the 25% margin |
|---|---|---|
| `semantic` source: `tool_contract.py` schema +15, `tools.py` SQL, `UcContext` and handler +65 | +80 | +100 |
| `semantic` tests: rules 1 to 6, with the edge cases of rule 1 in one table | +110 | +135 |
| YAML, `eval/config/tuned-d/arms.yaml`, not counted | +25 | +25 |

## Fixtures and the missing shapes

- **Fixtures come from repo data only:** The fake executor's rows are built from the compiled D layer that `compile_all` writes from the repo's `semantic/databricks/` sources. No live call is made, and no fixture is hand-written beyond the column order.
- **Recorded B2 tool results are not used:** Builders may not read B2 records. The B2 raw logs hold no `information_schema` rows for `referential_constraints`, `key_column_usage` or a multi-object `IN` query, because no B2 tool ran those reads.
- **Missing UC response shape:** No recorded live response exists for these three reads. The fake executor returns rows in the column order the `SELECT` names, as `test_tools.py` already does for `uc_describe`. The live check that the shape and SQL match Databricks goes to the tuned arm's dry run in "After B3".

## Rulings already made

- **Input by objects, not by question:** This is the lead's design call. N's `get_context` takes the question and ranks concepts in the graph. A UC version that took the question would need a ranking UC function and a layer redeploy, about +250 lines, and the redeploy is a live step. So the tool takes object names, and the model still finds the tables with `list_tables` first. olliz may overrule this in the brief review.
- **Offline only:** There are no live calls, no layer changes, no redeploy and no live dry run. Those go to "After B3".
- **Run setup is After B3:** The harness CLI reads `harness.yaml`, `arms.yaml` and `principals.yaml` from one config dir. `eval/config/tuned-d/` holds only `arms.yaml` on this branch. Wiring a tuned-D run, through a full config dir or a Phase 4 arm entry, is the tuned arm's run setup after B3. Do not add CLI options or new `Arm` enum members.
- **Fairness, by plan rev 7:** Fix 1 is charged to D's tuning budget, recorded as hours plus a list of changes. N gets an equal budget and may get matching tuning. The lead logs fix 1's hours on the board.
- **Dev questions and synthetic data only:**
  - No test or fixture holds question text from B2, the B3 pool or the dev set. That covers headline questions, pool questions and GQ22.
  - GQ22 is diagnosis, not a target, and the tests do not name it.
  - The objects the tests ask about are plain layer tables, chosen from the compiled layer.
- **No new dependency:** If one seems needed, stop. That is a hard limit.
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
- **Git:** Never write under `.git/info`, change shared git config or start a git gc. Never force-push, and push only `op/b3-uc-context`. Stage by path.
- **Warehouse:** `1ad956697a680c71` is never touched.
- **Guard:** A denied command is a finding. Report it, and do not retry it another way.

## No stalls

- End every script or long command with `< /dev/null`. A stray prompt then gets end of input and exits.
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 900 uv run pytest tests/pharma_eval < /dev/null`. Exit code 124 means the run timed out. Report it.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- Run and probe scripts write one line per step to a log file in scratch. If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Poll GitHub at most once every 60 seconds. `ci_wait.py` already does.
