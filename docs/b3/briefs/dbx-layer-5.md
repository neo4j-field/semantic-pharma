# Brief: dbx-layer-5

Branch `op/b3-dbx-layer-5`. This is the fifth branch of the lane in `docs/b3/briefs/dbx-layer.md`, and it builds P1. Cut it from the `op/b3-dbx-layer-4` tip `cba74f4b`. Then run `git merge b3` with the local ref before any other change. Every rule, ruling and hard limit in `dbx-layer.md`, `dbx-layer-2.md` to `dbx-layer-4.md` and `redesign-common.md` binds this branch. The tool contract is `docs/b3/tool-contract.md` through revision 3.5, with the rulings in `docs/b3/steps.md`.

## Scope

1. **P1, `uc_get_context` [dbx-layer.md rule 1, contract P1]:**
   - **Inputs and output shape:** It takes `question`, `role` and an optional `focus` list. Its output shape is N's `get_context` on b3, per "Lane C round 3 pushed" in `docs/b3/steps.md`. That includes `platforms` and `organization` in every result.
   - **Concepts:** They come from lane A's shared matcher.
   - **Keys:** Each item carries its key from the "P1 key list" line, and the result holds the sorted `knowledge_keys` list.
2. **Prior decisions [ruling (a)]:** Call `shared/decision_match.related_decisions` and do not copy its rule.
3. **Table status keys [ruling (b)]:** A table carries a `table_status:<table>` key when it has an entry in the status knowledge, whatever the status says.
4. **Platforms [ruling (c), "Platform text" line]:**
   - **Fields:** Each platform is `{name, description, physical_names, key}`.
   - **physical_names:** It is the layer's namespace prefix joined with each schema, then the federated namespace.
   - **ResourceNames mapping:** Both the names and the description pass it.
5. **Reports and semantic models [ruling (d)]:** These have no key form. Give the same fields as N.
6. **Tags:** `context_sql` stops reading tags and constraints live. P1 takes them from `tags_and_constraints`, the way P2 does on `dbx-layer-4`.
7. **Equal key sets:** An offline test runs D's and N's P1 on the same questions and compares their `knowledge_keys`. Use N's offline fakes, and pick questions that cover every key form. It is green only where the "Lane A ruling" line in `docs/b3/steps.md` lets D lack an item. Name every such pair in the report.
8. **Description:** Send D's P1 description in your report, written from N's `get_context` description by swapping only the four platform terms.
9. **P2 names usable on P4 [contract 3.6, seq's SHOULD]:** The `dbx-layer-4` names test also checks each `object` and `references` name with D's P4, `uc_join_path`. It skips P4 only for an FK whose two tables no approved join path in `join_paths.yaml` links, alone or in a chain. It computes that skip set with the test's own small walk over `join_paths.yaml`, never by calling either side's P4 and never from which P4 calls fail. Every other FK must pass P4. It asserts the skip set equals exactly the four FKs in the "P4 skip set" line in `docs/b3/steps.md`, the same set N's test asserts.
10. **Case collision [dbx-layer-4 review NIT 2]:** The case-free knowledge-name lookup raises when two names differ only in case, and a test shows it.
11. **Tests first, visibly [dbx-layer-4 review P1]:** Commit each test before its code, so the history shows red before green.

**Ruling, P1 stop:** Items 1 to 8 move to `dbx-layer-7`, after `dbx-layer-6` loads the P1 knowledge into D's layer and `neo-layer-7` moves N's P1 row shaping into `shared/`. This branch merges with items 9 to 11. See the "D's P1 stop" line in `docs/b3/steps.md`.

The 8 Databricks gap items, the 49 Genie-era gaps, S5's `tools.join_paths` snapshot, the S4 `dropped_items` wiring, the two join paths and the recompile go to `dbx-layer-6`.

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
