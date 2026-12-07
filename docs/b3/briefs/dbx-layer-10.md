# Brief: dbx-layer-10

Branch `op/b3-dbx-layer-10`, built by a second lane B builder, in parallel with `dbx-layer-9b`. Cut it from local b3. Every rule, ruling and hard limit in `dbx-layer.md`, `dbx-layer-2.md` to `dbx-layer-9b.md` and `redesign-common.md` binds this branch. It finishes lane B's remaining items. See the "dbx-layer-8" and "dbx-layer-9" lines in `docs/b3/steps.md`.

## Goal

D's layer snapshot covers everything D's agent can read, the compile report lists what Genie's limits drop, D's P2 serves the warehouse comment as N's does, and D's item parity list has no open gap.

## Acceptance rules

1. **S5, the snapshot:** `layer_snapshot` also hashes D's reference load, the `ref` and `memory` rows, and every compiled `tools` function body. So a change to `join_paths.yaml`, the certified queries or any store table changes the snapshot a run records. Move the `ARM_D_LAYER` pin in `tests/pharma_eval/test_supply_demo_fence.py` with it. A test changes one store row and one tools function body and checks that the snapshot moves each time.
2. **S4, the dropped items:** `compile.py` calls lane D's `genie.dropped_items(ctx.kb, space)` after `build_space` and writes the list into `compile_report.json` and `compile_report.md`. Use the physical space, per lane D's SHOULD 1. A test checks that the committed report's count equals the function's count on the committed space. Lane D measured 33 of 195.
3. **D's P2 `warehouse_comment`:** As contract P2, revision 3. It is the table's comment in `warehouse_metadata.yaml`, given only when it differs from `comment`, and null otherwise. It mirrors N's `tool_describe.py`. Then remove the four `warehouse_metadata` open gaps from `item_parity.yaml`. The item parity test must read D's P2 results for those items, as contract line "Table comments in P2" says, and not the load files.
4. **The 49 Genie-era gaps:** Show, with the item parity test's output, whether any of the 49 gaps from the Genie-era D layer is still open. Close each one that is still open, with a citation. If none is open, say so in your report with the test output.
5. **The `60_` literal decode:** Not needed. `dbx-layer-8` closed the two join path gaps through `ref.join_paths`. Do not build it.
6. **Recompile:** Recompile, and report the new snapshot id and the compile report's count changes.
7. **Merging with 9b:** `dbx-layer-9b` adds a `tools.context_store` function and is built at the same time. If it merges into b3 first, merge b3 into your branch and recompile, so that your snapshot hashes its function body. Never rebase a pushed branch.
8. **Tests first, visibly:** Commit each test before its code. Each commit cites its item: S5, S4, contract P2 or the gap item.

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

Stop and report if the diff passes 450 changed lines.
