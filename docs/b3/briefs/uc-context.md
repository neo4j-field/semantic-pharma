# Brief: uc-context

Branch `op/b3-uc-context`. Track: Phase 4, the tuned arm D plan, fix 1, by plan rev 7. The user gave the go for the offline build, relayed by toq at about 17:12Z. Revision 2, 2026-11-29T17:16Z, followed olliz's seven-point checklist. Revision 3, 2026-11-29T17:44Z, answers olliz's review of revision 2 (CHANGES REQUESTED: MUST 1 in rule 5, SHOULD 2 in rule 3, SHOULD 3 in rule 4, SHOULD 4 under Report), with a GO on the `semantic` budget. **olliz gives revision 3 a quick re-look before the builder starts.**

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
   - **Domain tags only:** `pages.domain_tag_statements` writes one key-only tag per domain, each with its own key. So the tool matches only on the set of domain tag keys, never on any other tag.
   - **Where the set comes from:** The set is `pages.domain_tag(product, names)` for each product in `load_knowledge(root).data_products`, the same source `deploy_scope._Targets.from_knowledge` uses.
   - **Names and when (olliz, GO note, 18:10Z):** The key set must use the deployed layer's `ResourceNames`, never `DEFAULT_NAMES`, so the keys match the deployed names. It is built once in `tools.configure()`, not on every call.
     - **Lead's reading:** `configure()` holds no `ResourceNames` and no knowledge root today. The module's other handlers take names from `ResourceNames.from_env()`, and `load_knowledge()` defaults to `DEFAULT_KNOWLEDGE_DIR`. So `configure()` builds the set from `load_knowledge()` at that default and `ResourceNames.from_env()`, and keeps it on the `DatabricksTools` it returns. This adds no parameter.
     - **Stop line:** If neither source works, stop and report. Add no new setting, parameter, env var or flag.
   - A metric view that is itself in `objects` is not listed twice.
   - **Test:** Rule 3's test includes an object that carries a non-domain tag, which it shares with a metric view outside its domain. That metric view is not listed.
4. **No new knowledge:** The result holds only what the deployed D layer holds: UC comments, tags, metric view definitions and join paths. The tool adds no descriptive text of its own beyond fixed field names and the C3 envelope. The test proves this:
   - It compiles the repo's D layer with `compile_all`, the way `tests/pharma_semantic_databricks/conftest.py` does.
   - It builds the fake executor's rows only from that compiled output, meaning the comments, constraints, tags and metric views it emits.
   - It calls the tool on a set of objects and checks every string value in the result against an allowed set, spelled out in the test:
     - the compiled strings: comments, tag keys and values, and metric view names and definitions;
     - the requested object names;
     - **Join edges by their parts:** Each edge, `"<t>.<c> = <t>.<c>"`, is split, and each table and column name must be a compiled name.
     - **Fixed UC values:** Any fixed UC enum values the result carries, such as `table_type` or `data_type` spellings, go in one small named constant set in the test.
   - No string passes by any other route. The test is not loosened case by case.
5. **Registered for tuned D only:**
   - `uc_get_context` is in `ARM_D_FIXED_TOOL_SCHEMAS`, with its input schema and a description, and in `TOOL_NAMES`, so `tool_handler("uc_get_context")` serves it. The schema stays in `ARM_D_FIXED_TOOL_SCHEMAS`, so `arm_tools.tool_shape()` still finds it.
   - **Tuned tools apart (olliz MUST 1):** `tool_contract.py` adds `TUNED_D_TOOLS: tuple[str, ...] = ("uc_get_context",)`. `ARM_D_FIXED_TOOLS` becomes the schema keys minus `TUNED_D_TOOLS`. With that, these two existing tests keep passing on the unchanged base `arms.yaml`:
     - **First test:** `tests/pharma_eval/test_tools.py::test_arm_registries_from_config` does not change. Do not edit that file.
     - **Second test:** `tests/pharma_semantic_databricks/test_tools.py::test_tool_names_match_the_harness_arm_d_tools` changes to check two things. `TOOL_NAMES` must equal the base D tools plus `TUNED_D_TOOLS`. The tuned file's D tools must equal the base D tools plus `uc_get_context`.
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

- `timeout 600 uv run pytest tests/pharma_semantic_databricks/test_tools.py tests/pharma_semantic_neo4j/test_arm_neutral_text.py tests/pharma_eval/test_tools.py::test_arm_registries_from_config tests/pharma_eval/test_policy_fairness.py < /dev/null`. The run includes `tests/pharma_semantic_databricks/test_tools.py::test_tool_names_match_the_harness_arm_d_tools`.
- The fast check, `uv run python scripts/b2/fast_checks.py < /dev/null`, must say CLEAN. Exit 3 means no slot came free, so run it again. The `semantic` raise comes on its own branch, `op/b3-semantic-budget`, which merges into `b3` before this branch does. If the fast check fails only on the `semantic` source budget before that merge, report it, and the lead asks you to `git merge b3` once the budget is in. Do not touch `scripts/b2/fast_checks.py`.
- Push `op/b3-uc-context` with `git push origin op/b3-uc-context`. Then run `uv run python scripts/b2/ci_wait.py op/b3-uc-context <full tip SHA> --worktree <your worktree> < /dev/null` in the background.

## Report

- **No layer change, proven (olliz SHOULD 4):** Run `compile_all` for the D layer once on the `b3` base and once on your tip, into two folders in scratch. Diff them once. Your report states that the output is byte-identical. This is a one-time diff, not a new test. It shows the `tool_contract.py` edit, which feeds `functions.certified_function`, did not reach the layer, and that no redeploy hides in the branch.
- **Lines:** Give the `semantic` source and test counts from the fast check.
- Push `op/b3-uc-context` with `git push origin op/b3-uc-context`. Then run `uv run python scripts/b2/ci_wait.py op/b3-uc-context <full tip SHA> --worktree <your worktree> < /dev/null` in the background.

## Budget

**Package:** All source lands in `semantic`, in `src/pharma_semantic/databricks/tools.py` and `src/pharma_semantic/shared/tool_contract.py`. The existing arm D UC handlers, `describe_sql`, `docs_sql` and `tool_handler`, all live there, and `pharma_eval.agent.arm_tools` only loads them. `src/pharma_eval/` does not change, and the tests go in `tests/pharma_semantic_databricks/`. So fix 1 adds no `eval` lines and stays outside olliz's four-branch `eval` raise. `eval/config/tuned-d/arms.yaml` is YAML outside `src/`, and no budget counts it.

**`semantic` today:** The budget is `(5100, 3450)`. The source count is about 11756, so the ratchet already fails any source rise. `("semantic", "tests")` only warns.

**olliz's ruling, GO:** `semantic` may grow by at most +100 source lines, for this branch only.
- **Where it lands:** The raise is on its own branch, `op/b3-semantic-budget`, with the brief `docs/b3/briefs/semantic-budget.md`. It sets the source number to the `b3` count plus 100, which is 11856 if the count is still 11756. It merges before this branch.
- **Stop line:** Stop and report if `semantic` source on your tip is more than 100 lines over the count on your `b3` base. Do not ask for more and do not touch the budget.
- **Tests:** `semantic` tests stay warn-only.
- **Later growth:** Any later `semantic` source growth cuts lines or comes back for a ruling.

**olliz's rulings, 2026-11-29T19:12Z, via toq:** These replace the stop line above.
- **Budget:** `semantic-budget` merged at 19:17Z with the source number 11858, which is 11756 + 102, for this branch only. It covers the restored `minItems` and the MUST below. Source on the tip must not pass 11858.
- **Test ratio:** olliz waiver, DuckDB fixture. This is a one-branch waiver up to 224/146 = 1.53. `TEST_RATIO` stays 1.2, so the fast check and CI's checks job fail on the `test ratio` line alone. The lead accepts that failure when it is the only one and every test shard is green. The 440-odd changed lines are accepted.
- **`minItems`:** Restored in the `get_context` schema.
- **The MUST:** An empty domain tag set raises a clear error in `context_sql`. The `or "NULL"` fallback is gone, the set is built once in `configure()` and kept, and one row in the bad-input table test shows that no domain tags give an error envelope. With no data products, the tag set is empty, so the same error covers that case. The lead's 19:14Z ruling dropped a separate `configure()` check so the count fits 11858.
- **For the review record:** olliz checked that `describe_sql` output on `3d02df28` is byte-identical to base `98b8f907` for three sample objects. So untuned arm D's `uc_describe` SQL is unchanged.

size estimate: 230 changed lines.

| Part | Estimate | With the 25% margin |
|---|---|---|
| `semantic` source: `tool_contract.py` schema and `TUNED_D_TOOLS` +17, `tools.py` SQL, `UcContext`, domain tag set and handler +65 | +82 | +100 |
| `semantic` tests: rules 1 to 6, with the edge cases of rule 1 in one table, the shared non-domain tag case, the allowed set by parts, and the updated names test | +123 | +150 |
| YAML, `eval/config/tuned-d/arms.yaml`, not counted | +25 | +25 |

## Fixtures and the missing shapes

- **Fixtures come from repo data only:** The fake executor's rows are built from the compiled D layer that `compile_all` writes from the repo's `semantic/databricks/` sources. No live call is made, and no fixture is hand-written beyond the column order.
- **Recorded B2 tool results are not used:** Builders may not read B2 records. The B2 raw logs hold no `information_schema` rows for `referential_constraints`, `key_column_usage` or a multi-object `IN` query, because no B2 tool ran those reads.
- **Missing UC response shape:** No recorded live response exists for these three reads. The fake executor returns rows in the column order the `SELECT` names, as `test_tools.py` already does for `uc_describe`. The live check that the shape and SQL match Databricks goes to the tuned arm's dry run in "After B3".

## Rulings already made

- **Input by objects, not by question:** This is the lead's design call. N's `get_context` takes the question and ranks concepts in the graph. A UC version that took the question would need a ranking UC function and a layer redeploy, about +250 lines, and the redeploy is a live step. So the tool takes object names, and the model still finds the tables with `list_tables` first. olliz accepted this call in the review of revision 2.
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
