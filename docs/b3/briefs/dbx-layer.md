# Brief: dbx-layer

Branch `op/b3-dbx-layer`. Track: lane B of `docs/b3/b3-improved.md`, phase R2. The driver wrote this brief on 2026-12-06. Read `docs/b3/briefs/redesign-common.md` first. Its rules bind this brief.

## Goal

Arm D becomes the Unity Catalog layer alone, with no Genie, and gets the D side of contract pairs P1 to P6. Lane C builds the N side of the same pairs at the same time.

## Acceptance rules

1. **P1, `uc_get_context`:** It takes `question`, `role` and an optional `focus` list, like N's `get_context`. It calls lane A's shared matcher for the concepts, then serves those concepts' content from D's layer: concepts, metrics, tables, join paths, business rules, policies, prior decisions and certified query names. Its output gives each item's knowledge key, so lane E can check that D and N return equal key sets.
2. **P2, `uc_describe_object`:** It replaces `uc_describe` and takes `object`, a table, metric or certified query name. It adds lane A's allowed values, units and status to the column facts it returns today. A metric adds its definition, and a certified query adds its inputs and text.
3. **P3, `uc_query_metric`:** It takes `metric`, `role`, optional `dimensions` and optional `filters`. It builds a `MEASURE()` query over the metric view, runs it with the existing statement runner and returns the SQL and up to 200 rows. A dimension or filter column the metric does not declare gives an error envelope and runs no SQL.
   - D's metric views compile from lane A's shared metric specs. Switch `metric_specs.py` and its callers to read them, and remove the specs it holds today.
4. **P4, `uc_join_path`:** It takes `from` and `to`, and applies the contract's P4 rule exactly over the approved join paths in D's compiled layer. It uses no other join source.
5. **P5 and P6:** `uc_trace_supply_exposure` and `uc_shortest_bom_path` keep their names and inputs. Their function bodies must equal the shared SQL in `semantic/shared/certified/` once whitespace is normalized. A test checks it.
6. **The 8 Databricks gap items:** D serves every `databricks` entry in `open_gaps`: every `platforms`, `roles`, `standards` and `teams` item, and the four table comments. Use the place that already serves the nearest kind of item. Then delete the `databricks` block from `item_parity.yaml`, after rebasing on lane A.
7. **No Genie in D:** No D tool calls Genie. `genie*.py` files stay with lane D.
8. **Descriptions:** Write each tool's description from N's description for the same pair, swapping only the contract's four platform terms. Lane E's test checks the pair. Name neither `MEASURE()` nor Cypher in a description. Lane E puts the descriptions in `tool_contract.py`. Send yours in your report, one per tool, and lane E copies them.
9. **Committed output:** Recompile the committed Databricks layer files, so `test_committed_compile.py` passes on your tip. Report whether `snapshot.json`'s id changes. It is expected to.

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
tests/pharma_semantic_databricks/test_foreign_docs.py
```

- **Not yours:** `genie*.py`, `semantic/databricks/genie/`, `tool_contract.py`, `arms.yaml` and everything under `src/pharma_eval/`. Ask through your report.
- **A new file:** If you need a new module, stop and report. The driver adds it to this list.
- **The deploy code:** `deploy*.py` stays as it is. If the new tools need a deploy change, stop and report.

## Stop line

Stop and report if the diff, without committed compile output, passes 600 changed lines.
