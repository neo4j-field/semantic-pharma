# Brief: l-one-sql-tool

**Track:** L, step B-5 of proposal section 9, part 1: the proposal section 6 row "Fence and Fabric agent tool". **Branch:** `wp/l-one-sql-tool`. **Written:** 2026-11-28T00:36:03Z by the lead.

## Goal

Give every arm one SQL tool over both catalogs. Today the base tools `list_tables`, `describe_table` and `run_sql` take a `platform` input and send Fabric statements straight to the Fabric SQL analytics endpoint, and a fence stops arms W and N from reading the federated `supply_demo` catalog on Databricks. In B2 every base tool runs on Databricks, where the Fabric tables are the federated foreign tables `supply_demo.dbo.<table>`. Delete the `supply_demo` part of the fence in `run_sql` and the auditor, and remove the agent's direct Fabric SQL route. The loader and the live key check keep their Fabric access.

Read these first. They are the spec:

- `docs/plans/fix-benchmarking.md` section 6, row "Fence and Fabric agent tool", and section 5.2.
- `docs/b2/design.md` section 3, the arm table and "Same base output", and section 6 "Names".

## Acceptance rules

1. **One SQL route:** `list_tables`, `describe_table` and `run_sql` take no `platform` input, and every call runs on the Databricks backend. Their schemas in `src/pharma_semantic/shared/tool_contract.py` change to match. The tool names stay.
2. **Both catalogs listed:** `list_tables` returns every table of both catalogs, each with its fully qualified lower-case name, `pharma_demo.<schema>.<table>` or `supply_demo.dbo.<table>`. `describe_table` takes those names and returns the frozen comments for native and foreign tables alike (design section 3 "Same base output").
3. **No `supply_demo` fence:** On every arm, `run_sql` accepts a read of a `supply_demo.dbo` table and a join across the two catalogs, and the auditor flags neither. One table-driven test.
4. **Semantic fence kept:** On the fenced arms, `run_sql` still refuses a statement that touches `pharma_semantic`, `information_schema`, the `system` catalog, SHOW, DESCRIBE, `IDENTIFIER(...)` or `TABLE_CHANGES(...)`, and the auditor still flags one. Keep or extend the existing test. Do not weaken this fence.
5. **No direct Fabric route for the agent:** No arm's tool set can reach the Fabric SQL analytics endpoint. Delete agent code that only served that route. Code the loader (`src/pharma_load/`) or the live key check uses stays, and nothing under `src/pharma_load/` or `src/pharma_infra/` changes. The `Platform` enum stays, because the loader and the infra code use it.
6. **Prompt facts:** The agent prompt no longer says the Fabric tables are T-SQL on a separate endpoint or that there is no cross-database join. It names the two catalogs, reached through the one SQL tool. Change only those sentences. Proposal step B-8 rewrites the template later.

## Paths

```paths
src/pharma_semantic/shared/tool_contract.py
src/pharma_semantic/shared/contracts.py
contracts/tables.json
contracts/tools.md
src/pharma_eval/agent/base_tools.py
src/pharma_eval/agent/sql_guard.py
src/pharma_eval/agent/sql_backends.py
src/pharma_eval/agent/config.py
src/pharma_eval/agent/cli.py
src/pharma_eval/agent/fakes.py
src/pharma_eval/agent/prompts.py
src/pharma_eval/agent/principals.py
src/pharma_eval/scoring/auditor.py
src/pharma_eval/scoring/sql_facts.py
src/pharma_eval/agent/arm_adapters.py
```

Added by the lead at fix round 1 (2026-11-28T01:23:02Z): `arm_adapters.py`, only to delete arm N's curated-text swap in the base tools, so rule 2 holds on every arm.

The fast check adds the matching test folders, such as `tests/pharma_eval/` and `tests/pharma_semantic_shared/`. Change the contracts files only if the least-code route needs it. If you need a path outside this list, such as `src/pharma_semantic/neo4j/catalog.py`, stop and report it. Do not touch `src/pharma_eval/scoring/cli.py`, `scoring_files.py`, `replay.py`, `answer_schema.py` or `compare.py`, because `wp/s-compare` owns them.

## Line budget

The eval and semantic packages are far over their budgets: about 8,700 and 13,000 source lines against 3,400 and 5,100. The fast check fails a branch that raises a package's source or test count. This branch should shrink both. If a count still rises, report the numbers and stop.

## Docs to update

The docstrings of the changed modules, such as the `sql_guard.py` header that describes the `supply_demo` fence. If `contracts/tools.md` is generated, regenerate it the way its freshness test says. No docs under `docs/`.

## Checks

- `uv run python scripts/b2/fast_checks.py < /dev/null`. It must end with `CLEAN`. Exit 3 means no slot came free, so run it again.
- Push `wp/l-one-sql-tool` and run `uv run python scripts/b2/ci_wait.py wp/l-one-sql-tool <full sha> < /dev/null` in the background. It must exit 0.

## Expected size

About 150 changed source lines and 150 changed test lines, with a net drop in both. No new module.

## Rulings already made

- The tool names `list_tables`, `describe_table` and `run_sql` stay. Only the `platform` input goes.
- C-2 checks federation live later. This branch changes no live setting and runs no live call. Recorded fixtures may be updated, never re-recorded.
- A committed generated file, such as `contracts/tables.json`, is regenerated as its freshness test says. If there is no CLI on the allow list for it, have the test write its rendered text to `tmp_path`, then copy it with Read and Write. Add no CLI, flag or setting for this.
- The certified queries, the Neo4j mirrored tools and the metadata-only graph come in later Track L branches, not this one.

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
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 900 uv run pytest tests/pharma_eval < /dev/null`. Exit code 124 means the run timed out. Report it.
- `ci_wait.py` has its own deadline. Run it in the background with no `timeout`.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Do not end your turn while a fast check or `ci_wait.py` you started is still running. Wait for its notice, then send the final report.
