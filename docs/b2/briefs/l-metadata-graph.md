# Brief: l-metadata-graph

**Track:** L, step B-5 part 3: the metadata-only graph. **Branch:** `wp/l-metadata-graph`. **Written:** 2026-11-28T05:51:48Z by the lead.

## Goal

The Neo4j graph today copies the Fabric supply network and the Databricks commercial reference tables into nodes, and two arm N tools walk those copies. Proposal section 6 "Metadata-only graph" says the graph holds no source rows from either platform. This branch removes the row load and the two tools that read it. Arm N keeps `get_context`, `get_reference` and `check_policy`. The next Track L branch, `l-certified-nodes`, adds the certified query nodes and brings their text out through `get_context`.

Read these first:

- `docs/plans/fix-benchmarking.md` section 6, the "Metadata-only graph" and "Certified queries" bullets, and the "Neo4j mirrored tools" row of the change table.
- `docs/b2/design.md` section 3, the exposure table and the "Graph content" bullet.
- `src/pharma_semantic/neo4j/build.py`, `supply.py`, `sources.py`, `tool_supply.py`, `tools.py`, `model.py` and `reference.py`, and `semantic/neo4j/README.md`.

## Acceptance rules

1. **No source rows:** The load plan holds no node or relationship built from a Fabric or Databricks source row. `compile_supply`, `supply.py`, `sources.py` and `TableSource` are deleted, with the node and relationship specs, the Cypher load and prune statements, the schema lines, the checks and the snapshot lines that only they used. `BuildInputs` loses `source`, and the build command reads no source table, so it needs no warehouse or Fabric connection. Catalog metadata, the knowledge compile and the imported reference sets stay. One test builds a plan from the test fixtures and checks that no node carries a label or key from a source table.
2. **Two tools gone:** `trace_supply_exposure` and `get_lead_times` are deleted from `NeoTools`, `tool_supply.py`, `semantic/neo4j/tools.cypher`, arm N in `eval/config/arms.yaml` and the arm N sections of `contracts/tools.md`. `get_lead_times` leaves `tool_contract.py`. `trace_supply_exposure` stays in `tool_contract.py`, because arm D's `uc_trace_supply_exposure` takes its input shape through `mirrors`, and arm D is unchanged. A test checks that arm N's registry is exactly `get_context`, `get_reference` and `check_policy`.
3. **Warehouse sets by metadata:** `get_reference` on an imported set returns its rows as today. On a warehouse set, whose rows came from the deleted commercial nodes, it returns the set's source table, key, fields and join, and no rows, so the agent reads the rows with `run_sql`. One table-driven test covers both kinds and an unknown set name.
4. **Prompt:** The arm N paragraph in `src/pharma_eval/agent/prompts.py` drops the sentence part that names the two tools and says `get_reference` gives the reference sets and, for a warehouse set, the table to query. Change only that sentence. The prompt template is B-8's work, so nothing else in the file changes.

## Paths

```paths
src/pharma_semantic/neo4j/
semantic/neo4j/
src/pharma_semantic/shared/tool_contract.py
src/pharma_eval/agent/prompts.py
eval/config/arms.yaml
contracts/tools.md
tests/pharma_eval/test_tools.py
```

The fence adds `tests/pharma_semantic_neo4j/`, `tests/pharma_semantic_shared/` and `tests/pharma_eval/` for you. In `tests/pharma_eval/`, change only `test_tools.py` and any test that fails because a deleted name is gone. Another open branch, `wp/r-bench-run`, also works in `tests/pharma_eval/`, on other files.

**Line budget:** The semantic package is over its source budget, so the branch must not raise the semantic source count. It will cut it by several hundred lines. The eval package is over budget too, so `prompts.py` must not grow. Report the source and test deltas for both packages.

## Docs to update

- The module docstrings of `build.py`, `tools.py` and `reference.py`.
- `semantic/neo4j/README.md`: what the graph holds and the arm N tool list.
- `contracts/tools.md`: the arm N tool list and the `get_reference` section for warehouse sets.
- The repository walkthrough also names `supply.py` and the five tools. Another open branch owns that file, so leave it. The lead fixes those two lines after both merge.

## Checks

- `uv run python scripts/b2/fast_checks.py < /dev/null`. It must end with `CLEAN`. Exit 3 means no slot came free, so run it again.
- Push `wp/l-metadata-graph` and run `uv run python scripts/b2/ci_wait.py wp/l-metadata-graph <full sha> < /dev/null` in the background. It must exit 0.
- The Docker integration test in `tests/pharma_semantic_neo4j/test_integration_docker.py` does not run locally. Update it to match, and say in the report that CI did not run it if it is skipped there.

size estimate: 900 changed lines, almost all deletions of whole files and functions. At most about 150 added lines.

## Rulings already made

- **O-5, arm N tool names:** Arm N keeps `get_context`, `get_reference` and `check_policy`. `trace_supply_exposure` and `get_lead_times` go, because they walk source rows. The lead logged this ruling.
- **Lead times:** The `lead_times` imported set stays, and `get_reference` serves it. The MES stage math in `tool_supply.py` goes with the tool.
- **Arm D unchanged:** `eval/config/arms.yaml` arm D stays as it is, including `mirrors: trace_supply_exposure`.
- **Knowledge text later:** The knowledge YAML lines that name `trace_supply_exposure` or `get_lead_times` stay for now. `l-certified-nodes` rewrites them with the certified query names, because a change there also recompiles the Databricks outputs. Do not touch `semantic/shared/` or `semantic/databricks/`.
- **Scrub list:** `eval/grader/scrub.yaml` belongs to `wp/s-extract`. Leave it. The names on it stay harmless.
- **No new tool:** Add no tool and no option. The certified query nodes are the next branch.

## Key requirements

### Keep the plan current

- Only the lead edits the plan. It holds the status of every phase.
- The lead updates the plan when a phase starts, when a checklist item is done, when a track stops and when a phase ends. Each update carries the time from `date -u`.
- Adding or removing work changes the scope, so it goes to the lead's blocked list, not into the plan. A builder reports such a need to the lead in its report.
- The lead does not start the next phase until the plan shows the current one Complete or Blocked.

### Keep the implementation simple and in scope

- The proposal's section 6 list and section 9 steps are the whole scope. An idea outside them goes in your report as a follow-up, and the lead puts it under "Later" in the audit log.
- Write the least code that meets the acceptance rules above. A maintained library or stock tool beats hand-written code.
- Each acceptance rule gets one test. Edge cases of one rule go in one table-driven test.
- Add no option, flag, setting, abstraction or process that the plan does not name.

## No stalls

- End every script or long command with `< /dev/null`. A stray prompt then gets end of input and exits.
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 900 uv run pytest tests/pharma_semantic_neo4j < /dev/null`. Exit code 124 means the run timed out. Report it.
- `ci_wait.py` has its own deadline. Run it in the background with no `timeout`.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Do not end your turn while a fast check or `ci_wait.py` you started is still running. Wait for its notice, then send the final report.
