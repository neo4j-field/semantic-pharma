# Brief: parity-join-paths

Branch `op/b3-parity-join-paths`, from b3 at the commit that adds this file. Every rule and hard limit in `redesign-common.md` binds this branch.

## Why

CI on b3 `ccf951f0` fails five `test_item_parity.py` cases, one per join path, with "misses set(), listed {'databricks'}". Lane B's merged round 1 serves join paths to arm D, so the `join_paths:*` databricks pair in `item_parity.yaml` no longer matches a missing item. The file's own rule says a fix removes its pairs.

## Acceptance rules

1. Delete the `join_paths:*` databricks pair from `open_gaps` in `item_parity.yaml`, and drop `join_paths` from the comment that lists the pairs opened in B3.
2. The five `join_paths:*` cases of `test_every_item_reaches_both_arms_or_is_listed` pass, run by node id. No other pair changes.
3. **Ruling, 2026-12-06:** The wildcard also covered two join paths D still does not serve, `Prescription to TherapeuticMarket` and `Supplier to finished goods (multi-level BOM)`. Replace the wildcard with one exact pair for each of those two. The comment keeps `join_paths` and says only those two remain open. The whole `test_item_parity.py` passes. Lane B round 2 serves both paths and deletes both pairs.

## Paths

```paths
tests/pharma_semantic_databricks/knowledge_parity/item_parity.yaml
```

## Stop line

Stop and report if the diff passes 10 changed lines.
