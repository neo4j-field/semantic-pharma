# Brief: l-certified-sql

**Track:** L, step B-5 of proposal section 9, part 2: the proposal section 6 row "Certified queries", arm D side. **Branch:** `wp/l-certified-sql`. **Written:** 2026-11-28T00:39:55Z by the lead. It starts after `wp/l-one-sql-tool` merges, because that branch owns `tool_contract.py` and `prompts.py` until then.

## Goal

Move the certified UC function bodies out of Python strings into one hand-written `.sql` file per query, and have arm D's compile wrap each file in a UC function. Arm N's load of the same text comes in the metadata-only graph branch, part 3.

Read these first. They are the spec:

- `docs/plans/fix-benchmarking.md` section 5.2 "Certified queries" and section 6, rows "Certified queries", "Neo4j mirrored tools" and "Databricks knowledge output".
- `docs/b2/design.md` section 3, the arm table row "Certified queries" and "Certified query parity", section 9.4 "Certified query match" and slot O-5 in section 14.
- `docs/b2/audit-log.md`, the 2026-11-28T00:36:03Z ruling on certified query content.

## Acceptance rules

1. **One file per query:** Each certified query is one file in `semantic/shared/certified/`, named `<query>.sql`. It holds one SELECT, which may start with `WITH` or `WITH RECURSIVE`, with named parameter markers `:<name>`. It reads only source tables, `pharma_demo.<schema>.<table>` and `supply_demo.dbo.<table>`. One table-driven test over every file parses it with `sqlglot` in the Databricks dialect and checks one statement, a SELECT, at least one parameter marker, and every table in one of the two source catalogs.
2. **The query set:** Two files.
   - `trace_supply_exposure.sql`: today's recursive trace body from `supply_functions.py`, with the join to the approved substitutes reference table and the output columns only that join fed removed. Parameters `:supplier_id` and `:material_id`, as today.
   - One file for the source part of today's `get_lead_times`: the shortest current BOM path from `:material_id` to `:finished_good`, one row per stage with the step, the material, its name and its type. The lead-time days, the material type defaults and their note come from the `lead_times` reference set, which is knowledge, so they are not in the file. Name the file for what it returns, under O-5.
3. **Arm D wraps each file:** The compile makes one UC function per file, named after the file, whose parameters are the file's markers as STRING. Its body is the file text with each `:<name>` replaced by `<function>.<name>`. The file is the only source of the body. The test checks that the compiled body of each function parses to the same `sqlglot` tree as its file with the markers bound that way.
4. **Python bodies gone:** The Python string bodies of the trace and the lead-time functions are deleted, with the helpers only they used. The bounded variant goes too: `compile_bounded`, its call sites and the committed `semantic/databricks/sql/61_functions_bounded*.sql` files. One recursive form stays, as B1 deployed it. `get_reference`, `check_policy` and `table_docs` keep their generated bodies, because they read knowledge or metadata, not source rows.
5. **Arm D tools match the files:** Arm D's UC function tools are one per certified file, named after the file, plus the `get_reference`, `check_policy` and `table_docs` tools as today. The arm D `get_lead_times` tool is gone. The tool schemas in `tool_contract.py` change to match. Arm N's tools do not change in this branch. If an existing test pins the arm D tool list or a D and N parity of the trace tools, update that test to the new list.
6. **Committed output regenerated:** The committed compile output under `semantic/databricks/` is regenerated the way its freshness test says. The proposal section 6 row "Databricks build output" (commit none of it) is a later Track X branch, not this one.

## Paths

```paths
semantic/shared/certified/
src/pharma_semantic/shared/tool_contract.py
contracts/tools.md
src/pharma_semantic/databricks/functions.py
src/pharma_semantic/databricks/supply_functions.py
src/pharma_semantic/databricks/function_definition.py
src/pharma_semantic/databricks/compile.py
src/pharma_semantic/databricks/tools.py
src/pharma_semantic/databricks/cli.py
src/pharma_semantic/databricks/common.py
src/pharma_semantic/databricks/joins.py
semantic/databricks/
src/pharma_eval/agent/prompts.py
eval/config/arms.yaml
eval/grader/scrub.yaml
```

Added by the lead at 2026-11-28T01:43:23Z, on the builder's report: `eval/config/arms.yaml`, only to swap arm D's `uc_get_lead_times` entry for the new certified tools (rule 5 removes the tool, and the tool tests pin `TOOL_NAMES` to the arm D list), and `eval/grader/scrub.yaml`, only to swap the removed tool name for the new ones.

The fast check adds the matching test folders. If you need a path outside this list, such as anything under `src/pharma_semantic/neo4j/`, `semantic/neo4j/`, `src/pharma_data/` or `semantic/shared/knowledge/`, stop and report it.

## Line budget

The semantic package is far over its budget: about 13,000 source lines against 5,100. The fast check fails a branch that raises the package's source or test count. This branch should shrink both, because the bodies move to `.sql` files and the bounded variant goes. If a count still rises, report the numbers and stop.

## Docs to update

The docstrings of the changed modules, such as the `functions.py` header that describes the bounded variant, and `semantic/databricks/README.md` if it names the bounded files. If `contracts/tools.md` is generated, regenerate it the way its freshness test says. No docs under `docs/`.

## Checks

- `uv run python scripts/b2/fast_checks.py < /dev/null`. It must end with `CLEAN`. Exit 3 means no slot came free, so run it again.
- Push `wp/l-certified-sql` and run `uv run python scripts/b2/ci_wait.py wp/l-certified-sql <full sha> < /dev/null` in the background. It must exit 0.

## Expected size

About 120 changed source lines with a net drop, two new `.sql` files of about 60 lines each, the regenerated output, and about 120 changed test lines with a net drop.

## Rulings already made

- A certified file reads only source tables, because arm N's `run_sql` cannot read `pharma_semantic` (audit log, 2026-11-28T00:36:03Z). Knowledge the old functions joined in reaches each arm through its knowledge tools.
- One recursive form. B1 deployed the recursive functions, and `deploy_plan.json` has no `61_` step. C-2 checks the live deploy later.
- Under O-5, each UC function is named after its `.sql` file. Report the names you chose. The lead fills O-5 in the design doc.
- This branch changes no live setting and runs no live call. Recorded fixtures may be updated, never re-recorded.
- A committed generated file is regenerated as its freshness test says. If there is no CLI on the allow list for it, have the test write its rendered text to `tmp_path`, then copy it with Read and Write. Add no CLI, flag or setting for this.
- Use `sqlglot`, already a dependency, for every parse. Write no SQL tokenizer or regex rewrite of the SQL.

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
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 900 uv run pytest tests/pharma_semantic_databricks < /dev/null`. Exit code 124 means the run timed out. Report it.
- `ci_wait.py` has its own deadline. Run it in the background with no `timeout`.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Do not end your turn while a fast check or `ci_wait.py` you started is still running. Wait for its notice, then send the final report.
