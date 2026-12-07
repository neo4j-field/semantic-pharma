# Brief: dbx-layer-8

Branch `op/b3-dbx-layer-8`, built by lane B's builder. Cut it from local b3 at `4cbf45fd` or later. Every rule, ruling and hard limit in `dbx-layer.md`, `dbx-layer-2.md` to `dbx-layer-7.md` and `redesign-common.md` binds this branch. This branch fills the store gaps that stopped P1 in `dbx-layer-7`. See the "dbx-layer-7 stop" line in `docs/b3/steps.md`.

## Goal

D's reference tables hold every field N's `get_context` serves, so `dbx-layer-9` can build P1 from the store alone.

## Acceptance rules

1. **Certified queries:** A ref table holds each certified query's name, description, inputs, text and the tables it reads. The rows equal what N's P1 serves for each query.
2. **Per-table fields:** D's store holds, for each table P1 can name:
   - the curated description and the warehouse comment as separate fields;
   - its platform;
   - `status_listed`;
   - its columns with their ordinal order.
   Keep `ref.table_docs` as it is if anything reads it. Add a table or columns, whichever is less code.
3. **Join path platforms:** Each join path carries its `platforms`, as N's concept join paths do.
4. **Rows equal the knowledge:** Extend `test_reference_store.py`'s DuckDB check to every new table and column. Each new table and column has a comment that says only what it holds, as `dbx-layer-7` rule 8 requires.
5. **No answers in the store:** `dbx-layer-6` rule 3 holds for every new row.
6. **Databricks strings [seq M1, carried over]:** Every new load goes through `sql_str`. Extend `dbx-layer-6` rule 8's string test to the new tables. It must include a certified query's SQL text with a quote and a newline.
7. **Recompile:** Recompile and give the snapshot id in the report.
8. **Tests first, visibly:** Commit each test before its code. Each commit cites `dbx-layer-7`'s stop report or a contract line.
9. **Not here:** P1's handler is `dbx-layer-9`. S5's snapshot, S4's `dropped_items` wiring and the 49 Genie-era gaps are `dbx-layer-10`.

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

Stop and report if the diff passes 400 changed lines.
