# Brief: dbx-layer-7

Branch `op/b3-dbx-layer-7`, built by lane B's builder. Cut it from local b3 at `3b6edba9` or later. Every rule, ruling and hard limit in `dbx-layer.md`, `dbx-layer-2.md` to `dbx-layer-6.md` and `redesign-common.md` binds this branch. The tool contract is `docs/b3/tool-contract.md` through revision 3.6, with the rulings in `docs/b3/steps.md`. This branch builds P1, which was `dbx-layer-5` items 1 to 8. See the "D's P1 stop" line and seq's review of it in `docs/b3/steps.md`.

## Acceptance rules

1. **P1 handler, `uc_get_context` [contract P1]:**
   - **Inputs:** It takes `question`, `role` and an optional `focus` list, as N's `get_context` does. The old `objects` input goes away.
   - **Output shape:** The output has N's `get_context` shape, with `platforms` and `organization` in every result.
   - **Concepts:** Lane A's shared matcher picks them, from the concept terms in D's `ref.concepts`.
2. **From D's own store [contract P1, own store]:** Every item's content comes from D's reference tables, read with SQL through D's connector. P1 never reads the knowledge YAML at run time, directly or through a loader.
3. **Shared shaping [neo-layer-7]:** Turn the rows into entries with `shared/context_shape.py`: `keyed`, `guided`, `concept_entry`, `platform_entry`, `context_table`, `knowledge_keys`, `context_policies`, `prior_decisions` and `described`. Do not copy their rules. If D's rows need a different shape first, convert them in D's code.
4. **Earlier rulings:** `dbx-layer-5` items 2 to 6 still hold:
   - prior decisions through `related_decisions`;
   - a `table_status` key for each table with a status entry;
   - platforms as `{name, description, physical_names, key}`;
   - reports and semantic models with N's fields;
   - tags from `tags_and_constraints`, not read live.
5. **No unratified expression [revision 3.5, dbx-layer-6 review]:** The store keeps every metric's expression, as N's graph does. P1 strips it through the shared `guided`. A test shows an unratified metric has no expression in D's P1 result.
6. **Equal results offline [seq M2's offline half]:**
   - **The runs:** A test runs D's P1 over the compiled load in DuckDB, as `test_reference_store.py` does, and N's P1 over N's offline fakes. It uses the same questions on both, and the questions cover every key form.
   - **The comparison:** It compares the `knowledge_keys` and then the whole result, value for value, after `ResourceNames`.
   - **Allowed differences:** A difference passes only where an open gap in `item_parity.yaml` allows it. Name each such pair in the report.
   - **Any other difference:** If a difference no open gap explains turns up, stop and report it.
7. **Description:** Send D's P1 description in your report. Write it from N's `get_context` description by the platform-term map in the contract. Lane E puts it and the new input schema in `tool_contract.py` on `arms-wire`. Until then, the handler checks its own inputs, as `uc_join_path` does today. Do not edit `tool_contract.py`.
8. **dbx-layer-6 review NITs:**
   - **NIT 1:** Delete the dead "Ref table DDL and rows" dialect rules in `test_purpose_agreement.py`.
   - **NIT 2:** In `item_parity.yaml`, give the reason each remaining Databricks open gap stays open.
   - **NIT 3:** The `ref.semantic_models` table comment says only what the table holds. It names no contract revision and no serving rule, because D's agent can read that comment. Recompile.
9. **Tests first, visibly:** Commit each test before its code. Each commit cites its source.

## Paths

```paths
src/pharma_semantic/databricks/artifacts.py
src/pharma_semantic/databricks/cli.py
src/pharma_semantic/databricks/common.py
src/pharma_semantic/databricks/compile.py
src/pharma_semantic/databricks/context.py
src/pharma_semantic/databricks/function_definition.py
src/pharma_semantic/databricks/functions.py
src/pharma_semantic/databricks/governance.py
src/pharma_semantic/databricks/joins.py
src/pharma_semantic/databricks/metric_specs.py
src/pharma_semantic/databricks/metric_views.py
src/pharma_semantic/databricks/pages.py
src/pharma_semantic/databricks/reference_load.py
src/pharma_semantic/databricks/snapshot.py
src/pharma_semantic/databricks/tools.py
src/pharma_semantic/databricks/uc_metadata.py
src/pharma_semantic/databricks/validate.py
semantic/databricks/compile_report.json
semantic/databricks/compile_report.md
semantic/databricks/governance/
semantic/databricks/knowledge/
semantic/databricks/metric_views/
semantic/databricks/snapshot.json
semantic/databricks/uc_metadata.json
tests/pharma_semantic_databricks/knowledge_parity/item_parity.yaml
tests/pharma_eval/test_supply_demo_fence.py
tests/pharma_semantic_databricks/
tests/pharma_semantic_shared/
```

## Stop line

Stop and report if the diff passes 400 changed lines. Also stop if any knowledge item P1 must serve has no row in D's store.
