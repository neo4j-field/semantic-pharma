# Brief: neo-layer-3

Branch `op/b3-neo-layer-3`, the third branch of the lane in `docs/b3/briefs/neo-layer.md`. Every rule, ruling and hard limit in `neo-layer.md` and `redesign-common.md` binds this branch. The tool contract is `docs/b3/tool-contract.md` through revision 3.3.

## Why

`op/b3-neo-layer-2` stopped at its 600-line stop line at a clean boundary, with rule 1, rule 6 and P2's tags and constraints still to build.

## Scope

1. **Rule 1, P1:** `get_context` picks concepts with lane A's shared matcher and gives each item's knowledge key in the revision 3.3 form.
2. **Rule 6:** N serves the 8 Neo4j gap items, including the `platforms`, `organization` and `aligned_with` blocks. Then delete the `neo4j` block from `item_parity.yaml`.
3. **Item parity:** `test_item_parity.py` reads N's and D's P2 results for the `warehouse_metadata` items, per revision 3.3 "Table comments in P2".
4. **P2 tags and constraints:** N calls `pharma_semantic.shared.tags_constraints.tags_and_constraints` after `op/b3-p2-shared` merges into b3. Merge b3 into this branch to get it. Never rebase once pushed.

5. **Test graph:** `tests/pharma_semantic_databricks/conftest.py` changes only to give `PlanGraph` answers for the new N reads: the platforms, the organization block, `aligned_with`, and `describe_object` for the four `warehouse_metadata` tables.

## Paths

```paths
src/pharma_semantic/neo4j/
semantic/neo4j/
tests/pharma_semantic_databricks/knowledge_parity/item_parity.yaml
tests/pharma_semantic_databricks/knowledge_parity/test_item_parity.py
tests/pharma_semantic_databricks/conftest.py
tests/pharma_semantic_databricks/test_certified.py
tests/pharma_semantic_neo4j/test_arm_neutral_text.py
tests/pharma_eval/test_supply_demo_fence.py
```

## Stop line

Stop and report if the diff passes 600 changed lines.
