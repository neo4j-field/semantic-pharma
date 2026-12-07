# Brief: dbx-layer-4

Branch `op/b3-dbx-layer-4`, the fourth branch of the lane in `docs/b3/briefs/dbx-layer.md`. Cut it from the `op/b3-dbx-layer-3` tip `cbc8e31d`, then run `git merge b3` with the local ref before any other change. Every rule, ruling and hard limit in `dbx-layer.md`, `dbx-layer-2.md`, `dbx-layer-3.md` and `redesign-common.md` binds this branch. The tool contract is `docs/b3/tool-contract.md` through revision 3.5, with the rulings in `docs/b3/steps.md`.

## Scope

These are the `dbx-layer-3` items that were not built.

1. **P2 tags and constraints:** This is `dbx-layer-3` item 2. D's P2 takes its tags and constraints from `tags_and_constraints` with the exact knowledge name, and no longer reads them live from information_schema. `object` and each FK's `references` are D's UC names through `uc_table`, per "Lane C round 4 review" in `docs/b3/steps.md`. A UC object that is not a knowledge table or metric gets empty tags and constraints. The tool keeps the name `uc_describe`. Lane E renames it.
2. **P2 names usable:** This is `dbx-layer-3` item 4.
3. **Non-finite numbers:** This is `dbx-layer-3` item 5.
4. **A second as_of date [dbx-layer-3 review NIT 2]:** A test shows the specs load at 2025-12-31, with that date in place and no `${AS_OF}` left.
5. **Stale test name [dbx-layer-3 review NIT 3]:** Rename `test_the_loaded_measure_and_filter_are_d_s_compiled_ones` to say what it checks now, and add a test for the "metric has no shared spec" error.

The table status key, `dbx-layer-3` item 3, is a P1 knowledge key. It moves to the branch that builds P1.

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

## Stop line

Stop and report if the diff passes 400 changed lines, counted from the b3 merge.
