# Brief: dbx-layer-9

Branch `op/b3-dbx-layer-9`, built by lane B's builder. Cut it from local b3 after `dbx-layer-8` merges. Every rule, ruling and hard limit in `dbx-layer.md`, `dbx-layer-2.md` to `dbx-layer-8.md` and `redesign-common.md` binds this branch.

## Goal

D's P1, `uc_get_context`, built from D's store. This branch carries rules 1 to 7 of `dbx-layer-7.md`, read as written, with the change below.

## Change to rule 6, prior decisions

N's offline fake serves no prior decisions, so the whole-result test cannot compare them. The ruling:
- **Whole result:** The equality test compares the whole result with `prior_decisions` taken out on both sides.
- **Decisions:** A second test checks that D's `prior_decisions` equals the shared `prior_decisions` helper over the same memory rows, for the same questions. At least one question has a related decision.
- **Live:** R5's live equality check compares the whole result, decisions included.

## Table status [dbx-layer-8 review NIT 3]

P1 serves each table's status, `replaced_by`, reason and the old tables it replaces, as N's does. `ref.table_status` stores `replaced_by` as a Unity Catalog name, so map it back to the knowledge name before shaping. A test covers one replaced table.

## Arm-neutral self-check [dbx-layer-8 recheck, SHOULD 1]

Add `"-- Mirrors 'trace_supply_exposure'."` to the flagged cases in `test_arm_neutral_text.py`'s self-check, so a substring widening of the certified-name exemption fails. You may add `tests/pharma_semantic_databricks/test_arm_neutral_text.py` to your paths.

## Paths and stop line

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

The paths are those of `dbx-layer-8.md`, plus the arm-neutral test. Stop and report if the diff passes 850 changed lines (raised from 400, then 600, then 730, by the driver's rulings in `docs/b3/steps.md`, "dbx-layer-9 stop", "dbx-layer-9 second stop" and "dbx-layer-9 review"), or if any knowledge item P1 must serve has no row in D's store.
