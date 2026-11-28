# Brief: l-certified-nodes

**Track:** L, step B-5 part 4: the certified query nodes. **Branch:** `wp/l-certified-nodes`. **Written:** 2026-11-28T06:47:36Z by the lead.

## Goal

Proposal section 6 says each certified query is one `.sql` file. Arm D's deploy wraps the file in a UC function. Arm N's load stores the same text as a graph node linked to its concepts, and the agent runs it with `run_sql`. Arm D already does its half, through `certified_function` in `src/pharma_semantic/databricks/functions.py`. This branch adds arm N's half and the test that both arms use the same file. It also rewrites the knowledge text that still names the two arm N tools that `l-metadata-graph` removed. B-5 is then done.

Read these first:

- `docs/plans/fix-benchmarking.md` section 6: the "Metadata-only graph" and "Certified queries" bullets, and the "Neo4j mirrored tools" and "Certified queries" rows of the change table.
- `docs/b2/design.md` section 3: the exposure table row "Certified queries" and the "Certified query parity" bullet.
- `semantic/shared/certified/*.sql`, `src/pharma_semantic/databricks/functions.py` (`certified_function`, `compile_functions`), `src/pharma_semantic/neo4j/model.py`, `tools.py`, `tool_context.py`, `semantic/neo4j/tools.cypher` and the plan builder that turns the shared knowledge into `LoadPlan` rows.

## Acceptance rules

1. **One reader:** A new module `src/pharma_semantic/shared/certified.py` reads `semantic/shared/certified/*.sql` into frozen `CertifiedQuery` values: the name (the file stem), the description (the leading `--` lines joined), the text (the rest of the file, with its `:<input>` markers kept), the input names and the tables the text reads. sqlglot parses the text as Databricks SQL and gives the input names (its placeholders) and the tables (CTE names left out). The reader raises when the folder holds no file or a file does not parse. `certified_function` takes a `CertifiedQuery` instead of a path and keeps its output the same, so the compiled Databricks outputs do not change. `CERTIFIED_DIR` moves to the new module. One table-driven test covers a good file, an empty folder and a file that does not parse.
2. **Graph nodes:** The load plan holds one `CertifiedQuery` node per file, keyed by `name`, with `description`, `text` and `inputs`. Each node has a `READS` relationship to each `Table` node its text reads. The committed rendered Cypher files are rendered again. One test builds the plan from the test fixtures and checks both nodes, their text and their `READS` tables.
3. **Same file on both arms:** One test checks, for every file, that arm D's compiled function of the same name and arm N's node both come from that file's `CertifiedQuery`. The function body is the text with the markers rewritten, and the node text equals the text.
4. **Out through `get_context`:** `get_context` returns a `certified_queries` list: each certified query whose `READS` tables meet the context tables, with its name, description, inputs and text, ordered by name. A question with no matching concept returns an empty list. One hand-written query in `semantic/neo4j/tools.cypher` reads them. One table-driven test covers a question whose tables a certified query reads, one whose tables it does not read, and one with no concept.
5. **Text names no removed tool:** The shared knowledge names no removed arm N tool. Rewrite these lines to name the certified query by its file name, for example "use the certified query `trace_supply_exposure`":
   - `semantic/shared/knowledge/business_rules.yaml:29`, which names `get_lead_times`. The stage days come from the `lead_times` reference set, and the stages from the certified query `shortest_bom_path`.
   - `semantic/shared/knowledge/join_paths.yaml:16`.
   - `semantic/shared/knowledge/semantic_model.yaml:112`.
   Change only the words that name a tool. Then compile the committed Databricks outputs in `semantic/databricks/` again with the existing compile command, so `test_committed_compile.py` passes. One test checks that no shared knowledge string names `get_lead_times` or an arm N tool that the registry does not hold.
6. **Tool text:** The `get_context` description in `tool_contract.py` adds that it returns the certified queries for those tables. The `get_reference` description no longer says only "a reference data set that the warehouses do not hold", because a warehouse set now returns its table. The arm N paragraph in `src/pharma_eval/agent/prompts.py` gets one sentence: run a certified query from `get_context` with `run_sql`, with its inputs bound. `contracts/tools.md` shows the `certified_queries` field in the `get_context` output. No test pins prompt text, so rule 6 needs no new test beyond rule 4 and the existing arm-neutral text test.

## Paths

```paths
src/pharma_semantic/shared/certified.py
src/pharma_semantic/shared/tool_contract.py
src/pharma_semantic/shared/knowledge.py
src/pharma_semantic/databricks/tools.py
src/pharma_semantic/neo4j/
src/pharma_semantic/databricks/functions.py
semantic/neo4j/
semantic/databricks/
semantic/shared/knowledge/business_rules.yaml
semantic/shared/knowledge/join_paths.yaml
semantic/shared/knowledge/semantic_model.yaml
src/pharma_eval/agent/prompts.py
contracts/tools.md
docs/b2/business-spec.md
```

The fence adds the matching `tests/` folders for you. Change no file in `tests/pharma_eval/` unless a test there fails because the `get_context` output gained a key. If one does, change only that assert and name the file in the report. `tests/scripts/` is out of bounds: `test_b2_*.py` are pinned setup files.

**Line budget:** The semantic package is over its source budget, so the branch must not raise the semantic source count. The new reader and the node add lines, and the header and body split leaves `functions.py`. Pay the rest with deletions of semantic source that has no caller, each listed for the reviewer. The eval package is over budget too, so `prompts.py` must not grow in lines: fold the new sentence into the existing arm N paragraph line. Report the source and test deltas for both packages.

## Docs to update

- The module docstrings of `certified.py`, `functions.py` and `tools.py`.
- `semantic/neo4j/README.md`: what the graph holds now includes the certified query nodes.
- `contracts/tools.md`: the `get_context` section.

## Checks

- `uv run python scripts/b2/fast_checks.py < /dev/null`. It must end with `CLEAN`. Exit 3 means no slot came free, so run it again.
- Push `wp/l-certified-nodes` and run `uv run python scripts/b2/ci_wait.py wp/l-certified-nodes <full sha> < /dev/null` in the background. It must exit 0. Pass the full 40-character SHA from `git rev-parse HEAD`.
- The Docker integration test in `tests/pharma_semantic_neo4j/test_integration_docker.py` does not run locally. If it counts nodes per label, add the new label there.

size estimate: 400 changed lines, most of them the rendered Cypher and the recompiled Databricks outputs.

## Rulings already made

- **The `.sql` files do not change:** The merged live script `scripts/live/federation_check.py` reads `semantic/shared/certified/*.sql` directly. The folder, the file names and the file format stay as they are. A change there is a stop for the lead.
- **Linked to concepts through tables:** The proposal says the node is "linked to its concepts". The graph already links each concept to its tables with `MAPPED_TO`, so `READS` to the tables links the node to its concepts. Add no `CertifiedQuery`-to-`Concept` relationship.
- **Tables by sqlglot:** The tables a file reads come from sqlglot, as in O-20. Do not list them by hand in any file.
- **Prior decisions:** `semantic/shared/knowledge/reference/prior_decisions.json` keeps `trace_supply_exposure` in its `used` list. That name now names a certified query. Add no relationship for it.
- **Arm D unchanged:** The compiled Databricks function bodies, `eval/config/arms.yaml` and the arm D tools do not change. Only the recompiled knowledge text in `semantic/databricks/` changes, from rule 5.
- **Other knowledge text stays:** Change only the words in rule 5 that name a tool. Other claims in those lines stay, even where they look out of date.
- **Budget pay, 2026-11-28T08:10Z:** The first build stopped at 1a9722f with semantic source net +46 and semantic tests net +77. The fence now adds `shared/knowledge.py` and `databricks/tools.py`, for their unused re-exports and `__all__` entries only. Those take semantic source to net 0 or below. Pay the 77 test lines inside the fenced `tests/` folders by folding existing tests that repeat one shape into one table-driven test, and by deleting tests that only check that a name or key exists. Lose no check of behavior. List each folded or deleted test for the reviewer. The pinned budgets do not change.
- **Accepted from the first build:** The two pinned hashes in `tests/pharma_eval/test_supply_demo_fence.py` change, because the layer changed. Arm D's `uc_get_reference` description changes with the shared schema. The rule 5 test sits in the databricks `test_arm_neutral_text.py`.
- **Business spec, 2026-11-28T07:58:29Z:** CI run 46121836108 is red only on `tests/scripts/test_spec_docs.py::test_business_spec_is_fresh`, because the rule 5 rewrite changed text that `docs/b2/business-spec.md` renders. The fence now adds that file. First run `git merge b2`, because b2 moved by code in the kit merge f1a5c35. Then make `docs/b2/business-spec.md` equal the render of `business_spec(kb)` in `scripts/b2/spec_docs.py`. Use the Edit tool, and change only the lines the rule 5 rewrite changed. Check it with `timeout 600 uv run pytest tests/scripts/test_spec_docs.py < /dev/null`. On a failure the assert names the folder that holds the render. Change no file in `tests/scripts/` and no other doc.
- **Not here:** `ARM_N_TOOLS` still holding `trace_supply_exposure`, and the unused `as_of` that `arm_adapters` passes, stay for a later branch. `src/pharma_eval/agent/` other than `prompts.py` belongs to the R track.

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
