# Brief: dbx-layer-11

Branch `op/b3-dbx-layer-11`, built by lane B after `dbx-layer-9b` merges. Cut it from local b3. Every rule, ruling and hard limit in `dbx-layer.md`, `dbx-layer-2.md` to `dbx-layer-10.md` and `redesign-common.md` binds this branch. Contract revision 3.8 gives the reason: lane E's cross-layer test found that D's P2 still has the pre-revision-3 shape.

## Goal

D's P2 returns the shape that contract revisions 3, 3.1 and 3.6 fix, so lane E's P2 pair test passes after the term map.

## Acceptance rules

1. **Shape:** D's P2 returns the keys `object`, `type`, `comment`, `warehouse_comment`, `tags`, `columns`, `constraints`, `definition`, `parameters`, `found` and `truncated`, as contract revision 3 says. `docs_unavailable` and `return_type` go, as revision 3.1 says.
2. **Type:** `type` is `TABLE`, `METRIC` or `CERTIFIED_QUERY`. D maps its information-schema and function types to these [contract 3.1, "P2 type"].
3. **Comment:** A table's and a column's `comment` is the curated description in `table_descriptions.yaml`, else the comment in the frozen `tables.json`. It carries no prose about related data products, concepts, reports or policies, and no "Ratified by" or guidance text. D never reads a live Unity Catalog comment for it [contract 3, 3.6].
4. **`warehouse_comment`:** It is the table's comment in `warehouse_metadata.yaml`, given only when it differs from `comment`, and null otherwise. It mirrors N's `tool_describe.py`. Then remove the four `warehouse_metadata` open gaps from `item_parity.yaml`, and make the item parity test read D's P2 results for those items [contract 3.3, "Table comments in P2"].
5. **Definition and parameters:** A metric's `definition` is its shared spec's expression, not the metric view YAML. A certified query's `definition` is its shared SQL text, and `parameters` holds `{"name", "type", "required"}` from the shared input schema [contract 3, 3.1].
6. **Columns:** Columns follow the frozen `tables.json` order [contract 3.8]. Each column has `name`, `type`, `nullable` as `YES` or `NO`, `comment`, `tags`, and `allowed_values`, `unit` and `status` when the shared knowledge declares them.
7. **Lookup:** Lookup ignores case, a table wins a tie, and an unknown name gives `found: false`, not an error.
8. **Fixture:** The `uc` fixture in `tests/pharma_semantic_databricks/test_tools.py` models a `routines` row for each certified query, so a certified query is found offline.
9. **Name unchanged:** Keep the tool name `uc_describe`. Branch `arms-wire` renames it to `uc_describe_object`.
10. **Least code:** Where N's `tool_describe.py` already builds a part of the shape from the shared knowledge, move that part to a shared module and call it from both sides, rather than writing it twice. Add `src/pharma_semantic/shared/` and `src/pharma_semantic/neo4j/tool_describe.py` changes only for that move.
12. **9b review follow-ups, test only:** The `dbx-layer-9b` review's SHOULD 1: the rule 1 test in `test_store_function.py` allows only the ArrayAgg, JSONFormat and Struct function types in the store function's body, and it forbids Where, Having, Qualify, Join and Limit nodes. It must refuse a caller function anywhere in the body, not only in WHERE: `current_user`, `user`, `session_user`, `is_member`, `is_account_group_member` and `current_recipient`, and any JOIN or HAVING that uses one. It must catch `HAVING user() IS NOT NULL` and a JOIN filter [seq, 9b acceptance]. NIT 1: the rule 3 grant test matches the grantee, ``TO `{role}` ``.
11. **Tests first, visibly:** Commit each test before its code. Each commit cites its contract revision line.

- **Cross-layer xfails:** Once lane E has merged, remove the strict xfails in `tests/pharma_semantic_shared/cross_layer/test_pairs.py` that name this branch, and only those. Each removed case must pass.

## Paths

```paths
tests/pharma_semantic_shared/cross_layer/test_pairs.py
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
src/pharma_semantic/shared/
src/pharma_semantic/neo4j/tool_describe.py
tests/pharma_semantic_neo4j/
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

## Stop line

Stop and report if the diff passes 500 changed lines.

## Review fixes, `db9de727` review AGREE

The review file is `dbx-layer-11-review.md`, sha256 `224b8576…`.

13. **Lane A column facts on D [review SHOULD 1]:** Add one D test that patches the knowledge so that one column has `allowed_values`, `unit` and `status`. The test checks that D's P2 serves all three. The two mutants that drop them must now fail.
14. **P2 pair case after lane E merges [review SHOULD 2]:** Lane E's P2 pair case reads N's types from the test fixture manifest. That manifest differs from `tables.json` on 74 column types. Production N reads the seed-42 manifest, and `test_committed_files` ties it to `tables.json`. When you remove the P2 strict xfail, the pair case compares every field except column type. It checks D's column types against `tables.json`, as this branch's own test does. It also checks N's column types against `tables.json` for all 43 tables, using N's P2 built from a fresh seed-42 manifest, through the `pharma_data` session fixture (SEED = 42), not the test fixture manifest and never a local `data/` folder. `data/manifest.json` is git-ignored and may be stale or missing in CI [seq M1 on `db9de727`]. Both sides then meet `tables.json`, so the pair stays whole. Change only `test_pairs.py`. If the change needs `sides.py` or the fixture manifest, stop and report.
15. **Later [review NITs 1 to 5]:** These go to the Later list:
    - the d_hay count of UC comments;
    - the `common.py` docs-function comment;
    - N's column comments from the manifest;
    - the second `tables.json` reader;
    - the object_description dicts;
    - the table-first tie order.
