# Brief: dbx-layer-6

Branch `op/b3-dbx-layer-6`, built by lane B's builder. Cut it from local b3 after `op/b3-dbx-layer-5` merges. Every rule, ruling and hard limit in `dbx-layer.md`, `dbx-layer-2.md` to `dbx-layer-5.md` and `redesign-common.md` binds this branch. The tool contract is `docs/b3/tool-contract.md` through revision 3.6, with the rulings in `docs/b3/steps.md`.

## Why

Contract P1 says each layer serves the matched concepts' content "from its own store". N's graph holds that content. D's layer does not: `item_parity.yaml` lists business rules, concept relationships, platforms, roles, semantic models, standards and teams as Databricks open gaps. Lane B's `dbx-layer-5` stop found this. See the "D's P1 stop" line in `docs/b3/steps.md`. This branch puts that content in D's own store, Unity Catalog, so `dbx-layer-7` can serve P1 from it.

## Acceptance rules

1. **D's store holds what P1 serves:** D's compile loads every kind of knowledge item that N's `get_context` reads from its graph into Unity Catalog reference tables, in the way `reference_load.py` already loads policies, roles and decisions. That covers concepts with their terms, maps and `aligned_with` standards, concept relationships, business rules, data products, platforms, teams, roles, metric guidance and table docs. Reuse a table D already loads when it holds the item. Each table and column has a comment.
2. **Rows equal the knowledge:** An offline test runs the compiled load SQL in DuckDB, as `test_join_path.py` runs the join-paths function, and checks that each table's rows equal the shared knowledge, item for item. A test fails if a knowledge item has no row.
3. **No answers in the store:** The tables hold knowledge items only. Never put warehouse data or query results in them [Decision 2].
4. **Open gaps close:** Remove from `item_parity.yaml`'s `open_gaps` each Databricks pattern this branch closes, and keep the item parity test green. List any pattern that stays open, with the reason. The two join paths and the two metrics stay as they are unless this branch closes them on the way.
5. **Gap citations:** Each commit cites the contract line, such as "contract P1, own store", or the `item_parity.yaml` pattern it closes.
6. **Compiled output:** Recompile `semantic/databricks/`. `test_committed_compile_matches_a_fresh_compile` passes.
7. **Tests first, visibly:** Commit each test before its code.
8. **Databricks string rules [seq M1]:** `sql_str` in `common.py` escapes with backslashes, the way Databricks reads them. DuckDB's plain literals do not. The DuckDB test reads the literals with Databricks' rules, as DuckDB `E'...'` strings or by decoding them in the test. It never bends the SQL to suit DuckDB. It compares value for value, and one fixture value holds an apostrophe, a backslash and a newline.
9. **Chain walk test [dbx-layer-5 review SHOULD 1]:** A unit test of the skip walk `_linked` in `test_tools.py` runs on made-up table sets. It covers a two-path chain, an unlinked pair and a table no path reads. Today every linked FK also has a direct path, so nothing tests the chain step.
10. **Not here:** The P1 handler, its schema and its description are in `dbx-layer-7`. S5's `tools.join_paths` snapshot, the S4 `dropped_items` wiring and the 49 Genie-era gaps are in `dbx-layer-8`.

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

Stop and report if the diff passes 400 changed lines, or if a knowledge kind has no clean table shape.
