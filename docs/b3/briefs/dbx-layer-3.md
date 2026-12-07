# Brief: dbx-layer-3

Branch `op/b3-dbx-layer-3`, the third branch of the lane in `docs/b3/briefs/dbx-layer.md`. Cut it from the `op/b3-dbx-layer-2` tip `36146098`, then `git merge b3` with the local ref before any other change. Every rule, ruling and hard limit in `dbx-layer.md`, `dbx-layer-2.md` and `redesign-common.md` binds this branch. The tool contract is `docs/b3/tool-contract.md` through revision 3.5.

## Scope

1. **Shared specs:** Build `dbx-layer.md` rule 3. `metric_specs.py` and its callers switch to the shared metric specs, and D's own spec copy is deleted. The committed compile must match a fresh compile after the switch.
2. **P2 tags and constraints:** Build them in N's shape, from `op/b3-neo-layer-4` `src/pharma_semantic/neo4j/tool_describe.py`. Use the `tags_and_constraints` call with the exact knowledge name, the `tags` and column `tags` maps, and constraints with the PK first and then each FK in the shared order. A certified query gets empty tags and constraints. The form of `references` follows the lane C round 4 review's ruling in `docs/b3/steps.md`. If that ruling is not logged when you reach it, use the knowledge name and report it.
3. **Table status key:** Build the rule in "Lane C round 3 merged", NIT 2, where it applies to P2's output.
4. **P2 names usable [seq condition, "P2 names usable" in `docs/b3/steps.md`]:** A test walks every FK in the plan. Every `object` and `references` name that D's P2 gives must be accepted as a table name by D's `run_sql` and `uc_describe`.
5. **Non-finite numbers [lane B round 2 review N1]:** P3's filter value model rejects inf and NaN with `allow_inf_nan=False`. A test shows that each one runs no SQL.

P1, the gap items, the 49 Genie-era gaps, S5, the dropped-items wiring, the two join paths and the recompile with its snapshot id all go to `dbx-layer-4`.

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

Stop and report if the diff passes 600 changed lines, counted from the `op/b3-dbx-layer-2` tip without the b3 merge. Deleted lines count.
