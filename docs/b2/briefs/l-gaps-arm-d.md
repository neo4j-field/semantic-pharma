# Brief: l-gaps-arm-d

**Track:** L, B-8 part 3, the one-sided gaps on arm D. **Branch:** `wp/l-gaps-arm-d`. **Written:** 2026-11-28T16:56:30Z by the lead.

## Goal

The item parity test `tests/pharma_semantic_databricks/knowledge_parity/test_item_parity.py` lists 24 open gap pairs in `item_parity.yaml`. Three of them are one-sided gaps on arm D. Each is an item kind that reaches arm N but not arm D:

- `concepts:*` on `databricks`. Arm D gets each concept's name and synonyms, but not its `definition`.
- `data_products:*` on `databricks`. Arm D gets each data product's name, owner and status, but not its `description`.
- `reports:*` on `databricks`. No arm D output names a report or gives its `description`.

Make arm D's outputs carry all three, and remove those three pairs from `open_gaps`. The operator's ruling stamped 15:35Z sets the B-8 rule for C-8: no one-sided gap is left.

Read these first:

- `docs/b2/design.md` lines 63 to 91, the knowledge table and the parity rules.
- `docs/b2/briefs/l-knowledge-parity.md`, with rulings 1 and 2, for how the test reads each arm's outputs. Arm D's reach is the `d_hay` fixture: the Genie space, `uc_metadata.doc_rows(ctx)`, the metric views and the SQL functions.
- `src/pharma_semantic/databricks/uc_metadata.py`, mainly `concept_text` and `table_doc`.
- `src/pharma_semantic/shared/knowledge_schema.py` for `Concept`, `DataProduct` and `Report`.

## Acceptance rules

1. **Concepts reach arm D:** For every concept, its name and its `definition` appear in an arm D output, as the item test reads it. The `concepts:*` / `databricks` pair is gone from `open_gaps`, and the item test passes.
2. **Data products reach arm D:** For every data product, its name and its `description` appear in an arm D output. The `data_products:*` / `databricks` pair is gone from `open_gaps`, and the item test passes.
3. **Reports reach arm D:** For every report, its name and its `description` appear in an arm D output. The `reports:*` / `databricks` pair is gone from `open_gaps`, and the item test passes.
4. **Real output:** The text reaches arm D through the real `doc_rows` path, which the deploy writes as UC comments and `ref.table_docs` rows. No test-only copy counts. Extend the existing `table_doc` or `doc_rows` test in `tests/pharma_semantic_databricks/` with one table-driven case per rule.

## Paths

```paths
src/pharma_semantic/databricks/uc_metadata.py
semantic/databricks/
tests/pharma_semantic_databricks/
tests/pharma_eval/test_supply_demo_fence.py
```

**Committed compile, 17:03:08Z:** The builder found that the new comment text changes the committed compile output, which `test_committed_compile.py` and `test_compile.py` compare against. So `semantic/databricks/` joins the fence. Regenerate the committed output the way its freshness test and `semantic/databricks/README.md` say, with `pharma-dbx compile` on the fixture manifest and the generator data, ending with `< /dev/null` and wrapped in `timeout`. The compile only reads `data/`, and nothing is written there. Commit only the files the compile changes. Then update `ARM_D_LAYER` from the new committed files, as the layer pin above says.

**Layer pin:** `tests/pharma_eval/test_supply_demo_fence.py` pins the arm D layer hash as `ARM_D_LAYER`. If your change moves that hash, update that one constant and name it in your report. Change nothing else in that file.

**Line budget:** Do not raise the semantic source count. Pay for each new `src/` line inside `src/pharma_semantic/databricks/`, by removing code that nothing calls or that repeats other code. Name each removal in your report. The pinned 1.2 test ratio applies once the branch adds a source line, so keep the tests lean. Test-line payback waits until B2.b ends, under the operator's ruling stamped 15:55Z. If the fast check still fails a budget, stop before you push and report the number. Do not cut a rule to fit.

## Docs to update

None. The lead checks the design's knowledge table at the B-8 end.

## Checks

- `uv run python scripts/b2/fast_checks.py < /dev/null`. It must end with `CLEAN`. Exit 3 means no slot came free, so run it again.
- `timeout 900 uv run pytest tests/pharma_semantic_databricks tests/pharma_eval/test_supply_demo_fence.py < /dev/null`.
- Push `wp/l-gaps-arm-d` and run `uv run python scripts/b2/ci_wait.py wp/l-gaps-arm-d <full sha> --worktree <your full worktree path> < /dev/null` in the background. It must exit 0.
- Docker is not needed. Use the existing offline fakes.

size estimate: 120 changed lines

## Rulings already made

- **Where the text goes:** Extend `table_doc`, the table-level comment.
  - A ratified table's line for each of its concepts gains the concept's `definition`.
  - Its data product line gains the product's `description`.
  - A table gains a report line for each report whose `reads` names it, with the report's name and `description`.
  - Use plain sentences in the style of the existing ones. If an item maps to no documented table, put it on a table it does name, or report the item and stop. Do not add a new arm D tool or output.
- **No knowledge change:** Do not change the knowledge YAML under `semantic/shared/knowledge/`, the arm N tools, the Cypher or the Genie space builder.
- **Other pairs stay:** Remove only the three pairs above. Do not touch the two-sided pairs or the `table_status:pharma_demo.sandbox.*` / `neo4j` pair. The lead briefs the sandbox pair as its own branch.
- **`not_expressible.yaml` stays `[]`:** All three gaps are ones a layer fix closes.
- **No strategy text:** The comments give the knowledge text as it is. Add no hint about how an agent should use it, because one prompt shape and no strategy hints is a design rule.
- **Offline:** Add no live call, recorded or not. C-3's deploy writes the new comments live.

## Key requirements

### Keep the plan current

- Only the lead edits the plan. It holds the status of every phase.
- The lead updates the plan when a phase starts, when a checklist item is done, when a track stops and when a phase ends. Each update carries the time from `date -u`.
- Adding or removing work changes the scope. The lead decides it and logs the call on the board. A builder reports such a need to the lead in its report.
- The lead does not start the next phase until the plan shows the current one Complete or Blocked.

### Keep the implementation simple and in scope

- The proposal's section 6 list and section 9 steps are the whole scope. An idea outside them goes in your report as a follow-up, and the lead puts it under "Later" in the audit log.
- Write the least code that meets the acceptance rules above. A maintained library or stock tool beats hand-written code.
- Each acceptance rule gets one test. Edge cases of one rule go in one table-driven test.
- Add no option, flag, setting, abstraction or process that the plan does not name.

## No stalls

- End every script or long command with `< /dev/null`. A stray prompt then gets end of input and exits.
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 900 uv run pytest tests/pharma_semantic_databricks < /dev/null`. Exit code 124 means the run timed out. Report it.
- The full suite runs only in CI. Run only the test files you change locally.
- `ci_wait.py` has its own deadline. Run it in the background with no `timeout`.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Do not end your turn while a fast check or `ci_wait.py` you started is still running. Wait for its notice, then send the final report.
