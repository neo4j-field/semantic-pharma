# Brief: dbx-layer-9b

Branch `op/b3-dbx-layer-9b`, built by lane B's builder. Cut it from local b3 after `dbx-layer-9` merges. Every rule, ruling and hard limit in `dbx-layer.md`, `dbx-layer-2.md` to `dbx-layer-9.md` and `redesign-common.md` binds this branch. It fixes MUST 3 of the `dbx-layer-9` review: the role principals cannot read the `ref` and `memory` tables P1 selects. See the "dbx-layer-9 review" line in `docs/b3/steps.md`.

## Goal

D's P1 reads its store through one compiled `tools` SQL function that runs with its owner's rights, as `uc_join_path` reads `join_paths`. No grant changes.

## Acceptance rules

1. **The function:** Compile one table function in D's `tools` schema. It returns the store's rows: one row per store table, holding that table's rows as one JSON array, as P1's statement does today. Build it next to `join_paths_function` in `functions.py`. Its comment says only what it returns. It takes no argument and filters nothing by caller: no `current_user()` and no `is_account_group_member()`. Role shaping stays in the shared helpers, as on N. A test on the compiled body checks this [seq C1].
2. **P1 calls it:** P1 runs one `SELECT` over that function and nothing else. The DuckDB equality and decisions tests run through the same SQL, so they still prove equality with N.
3. **No grant change:** `grants_pharma.sql` and the infra grants are unchanged. A test checks that every role that can call `uc_join_path`'s function can call the new one, from the compiled grants.
4. **Every arm's run_sql refuses it [seq M1]:** An owner's-rights function hands any caller D's whole store. So the existing refusal must hold for W, K, N and D on a statement that names the function fully qualified and backticked. A bare or two-part name needs no refusal: the session pins the default catalog to `pharma_demo` and the guard allows only one SELECT, so such a name cannot reach `pharma_semantic`, as for `join_paths` today (driver ruling, `docs/b3/steps.md`, "dbx-layer-9b stop"). For W, N and K that is `auditor_flags` through `fence.arms` in `cli.py`. For D it is `RUN_SQL_FENCED_ARMS`. Give the test's node id and result in the report. If that test needs a path outside this brief, stop and report.
5. **Recompile:** Recompile and report the snapshot id and the compile report's count changes.
6. **Tests first, visibly:** Commit each test before its code. Each commit cites the `dbx-layer-9` review MUST 3.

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
tests/pharma_semantic_databricks/test_arm_neutral_text.py
```

## Stop line

Stop and report if the diff passes 300 changed lines.
