# Brief: dbx-layer-2

Branch `op/b3-dbx-layer-2`. This is the second branch of the lane in `docs/b3/briefs/dbx-layer.md`. It ships the rules the lane B split line in `docs/b3/steps.md` gives round 2. Every rule, ruling, stop line and hard limit in `dbx-layer.md` and `redesign-common.md` binds this branch. The tool contract is `docs/b3/tool-contract.md` through revision 3.3, which seq closed at b3 `1015e708`.

Round 2 also takes these items from the lane B review, `dbx-layer-review.md` [S5]: `snapshot.py` covers `tools.join_paths`, so a change to `join_paths.yaml` changes the layer snapshot a run records. The ARM_D_LAYER pin moves with it.

Round 2 also wires lane D's `genie.dropped_items(ctx.kb, space)` into `compile_report.json` after `build_space`, so the report lists every shared item Genie's limits drop [S4, lane D merge line in `docs/b3/steps.md`].

Round 2 also serves the join paths `Prescription to TherapeuticMarket` and `Supplier to finished goods (multi-level BOM)` to D, and deletes their two exact pairs from `item_parity.yaml` [parity-join-paths.md rule 3].

Round 2 gives each P1 item the knowledge key in the list on the "P1 key list" line in `docs/b3/steps.md`, the same list lane C builds, and the sorted `knowledge_keys` list.

This file exists because the fast check's scope fence reads the brief named after the branch.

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
```
