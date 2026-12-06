# Brief: knowledge-gaps

Branch `op/b3-knowledge-gaps`. Track: lane A of `docs/b3/b3-improved.md`, phase R2. The driver rewrote this brief on 2026-12-06 for the redesign. It replaces the brief held on 2026-11-29. Read `docs/b3/briefs/redesign-common.md` first. Its rules bind this brief. Lane A merges first, and lanes B to E rebase on it.\n\n**Ruling, 2026-12-06:** Rule 5 changes. `KNOWLEDGE_OPEN_GAPS` is empty on this branch, and the K test checks that K hides nothing and K's text holds every shared item. The test no longer compares K with `open_gaps`. The R3 gate checks that `open_gaps` is empty, so no run starts while a layer still lacks an item K holds. This branch may pass the 600-line stop line, as `docs/b3/steps.md` logs. `tests/pharma_eval/test_new_arms.py` joins the paths, for the K test only.

## Goal

Lane A owns the shared knowledge and the shared code both layers compile from. It gives lanes B and C one source for every new fact, so neither layer gets a fact the other lacks (plan Decision 2).

## Acceptance rules

1. **The shared question matcher, contract P1:** A new module in `src/pharma_semantic/shared/` turns a question, a role and an optional focus list into a sorted tuple of concept names from `domain.yaml`.
   - Build it from N's current matching rule, the `context_terms` statement in `semantic/neo4j/tools.cypher` and its caller in `src/pharma_semantic/neo4j/tool_context.py`. Its words come only from the shared knowledge: concept names, their synonyms and the table and metric names that map to them.
   - A table-driven test pins its output on fixture questions you write yourself. Write them from the shared knowledge, never from any pool or B2 question.
   - Lanes B and C call this module. Lane A does not change their files.
2. **Shared metric specs, contract P3:** The metric specs that `src/pharma_semantic/databricks/metric_specs.py` holds today move to the shared knowledge, so N can build the same SQL.
   - Each ratified metric in `metric_links.yaml` gets one shared spec: its source tables, its expression, its declared dimensions and its declared filter columns, all in platform-neutral form. A shared typed loader in `src/pharma_semantic/shared/` reads them.
   - The specs must hold exactly what `metric_specs.py` holds today, so D's metric views compile to the same SQL as now. A test checks that each shared spec matches today's `MetricSpec` field by field. Lane B switches D to read the shared specs. Lane A does not edit `metric_specs.py`.
3. **Richer column facts, contract P2:** The shared knowledge declares allowed values, units and certified, deprecated or sandbox status for the columns and tables where `b2-diagnosis.md` shows the agent needed them.
   - Each declaration cites its diagnosis item in a YAML comment.
   - Allowed values come from the existing knowledge files and the diagnosis, never from sampling the warehouse or the data generator.
   - The shared knowledge schema and loader accept the new fields, with a test.
4. **The item parity list:** Lane A owns `tests/pharma_semantic_databricks/knowledge_parity/item_parity.yaml` and its test.
   - Regroup `open_gaps` into two blocks, all `databricks` entries, then a blank line and a comment line, then all `neo4j` entries. Lanes B and C each delete their own block when they serve those items, so their merges do not conflict.
   - Arm D no longer holds Genie. The test's `d_hay` stops reading the Genie space, so D's parity counts only what D serves. If that opens new D gaps, add them to the `databricks` block and list them in your report.
5. **K's text, the 16 gap items:** K's knowledge text holds every gap item. Lane A owns `KNOWLEDGE_OPEN_GAPS` and K's text in `src/pharma_eval/agent/prompts.py` [N4]. When B and C serve the gaps, K no longer leaves anything out, so `KNOWLEDGE_OPEN_GAPS` becomes empty. Make that change on this branch, and keep the test that K's text and the layers hold the same items.
6. **New certified queries:** Add none in this branch unless `b2-diagnosis.md` names one. If it does, stop and report first, because each one needs a contract change.

## Paths

```paths
src/pharma_semantic/shared/
semantic/shared/
src/pharma_eval/agent/prompts.py
tests/pharma_semantic_databricks/knowledge_parity/
tests/pharma_eval/test_new_arms.py
```

- **`prompts.py`:** Touch only `KNOWLEDGE_OPEN_GAPS`, K's text and the code that builds K's text. Lane E owns the rest of the file.
- **`src/pharma_semantic/shared/tool_contract.py`:** Lane E owns it. Do not edit it.
- **Committed compile output:** If `test_committed_compile.py` fails because a committed compile file must change, that change belongs to lane B. Report it.

## Stop line

Stop and report if the diff passes 600 changed lines.
