# Brief: neo-layer-4

Branch `op/b3-neo-layer-4`, the fourth branch of the lane in `docs/b3/briefs/neo-layer.md`, cut from the pushed tip of `op/b3-neo-layer-3`. Every rule, ruling and hard limit in `neo-layer.md`, `neo-layer-3.md` and `redesign-common.md` binds this branch. The tool contract is `docs/b3/tool-contract.md` through revision 3.4.

## Why

`op/b3-neo-layer-3` reached its 600-line stop line with rule 1, rule 6 and item parity built. The queued items move here.

## Scope

1. **Merge b3:** Merge b3 into this branch, never rebase, to get `pharma_semantic.shared.tags_constraints`.
2. **P2 tags and constraints:** N's P2 calls `tags_and_constraints` with the exact knowledge name, after its case-free lookup.
3. **Round 2 review NITs 1 to 3:** As the "Lane C round 2 merged" line in `docs/b3/steps.md` gives them.
4. **Revision 3.4:** P3 binds every value as a STRING parameter, with a number's text from `json.dumps`.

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

Stop and report if the diff from the `op/b3-neo-layer-3` tip, without the b3 merge, passes 400 changed lines.
