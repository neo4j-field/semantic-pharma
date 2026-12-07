# Brief: dbx-layer-2

Branch `op/b3-dbx-layer-2`. This is the second branch of the lane in `docs/b3/briefs/dbx-layer.md`. It ships the rules the lane B split line in `docs/b3/steps.md` gives round 2. Every rule, ruling, stop line and hard limit in `dbx-layer.md` and `redesign-common.md` binds this branch. The tool contract is `docs/b3/tool-contract.md` through revision 3.3, which seq closed at b3 `1015e708`.

Round 2 also takes these items from the lane B review, `dbx-layer-review.md` [S5]: `snapshot.py` covers `tools.join_paths`, so a change to `join_paths.yaml` changes the layer snapshot a run records. The ARM_D_LAYER pin moves with it.

Round 2 also wires lane D's `genie.dropped_items(ctx.kb, space)` into `compile_report.json` after `build_space`, so the report lists every shared item Genie's limits drop [S4, lane D merge line in `docs/b3/steps.md`].

Round 2 also serves the join paths `Prescription to TherapeuticMarket` and `Supplier to finished goods (multi-level BOM)` to D, and deletes their two exact pairs from `item_parity.yaml` [parity-join-paths.md rule 3].

Round 2 gives each P1 item the knowledge key in the list on the "P1 key list" line in `docs/b3/steps.md`, the same list lane C builds, and the sorted `knowledge_keys` list.

Round 2 also builds to revisions 3.3 and 3.4 and these rulings in `docs/b3/steps.md`:
- P3, P5 and P6 run as the run's principal, never as the `role` argument, with a test. P3's columns follow 3.3's order. P3 binds every value as a STRING parameter, with a number's text from `json.dumps`, and filters on the metric view's dimension.
- The "P1 key list" line, and the "Platform text" line: the platforms' descriptions pass the same ResourceNames mapping as their physical names.
- The p2-shared recheck NIT: a test that the knowledge table set equals the manifest's tables.
- D's P2 calls `tags_and_constraints` with the exact knowledge name, after its case-free lookup.

`tests/pharma_semantic_databricks/conftest.py` is also in lane C's paths, for `PlanGraph` answers only. Change it only if a D test needs it, and say so in the report.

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
tests/pharma_semantic_databricks/
tests/pharma_semantic_shared/
```
