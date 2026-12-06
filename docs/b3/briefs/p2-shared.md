# Brief: p2-shared

Branch `op/b3-p2-shared`, built by lane B's builder before `op/b3-dbx-layer-2`. Every rule and hard limit in `redesign-common.md` and `dbx-layer.md` binds this branch. The rule it ships is contract revision 3.1, "P2 tags and constraints", in `docs/b3/tool-contract.md`.

## Why

Contract 3.1 says D and N derive P2's tags and constraints from the shared knowledge by one shared function, using the rules D's compile uses today. Both round 2 branches need that function, so it ships first, on its own, and both lanes then call it.

## Acceptance rules

1. **One shared function:** A function in `src/pharma_semantic/shared/` takes the shared knowledge and one table name, and returns that table's tags and constraints as frozen dataclasses. Tags are the policy tags and the certification tag. Constraints are the informational primary and foreign keys. It gives nothing else.
2. **Same rules as D today:** The function uses the rules D's compile uses today. D's compile calls it in place of its own copy of those rules.
3. **D's output unchanged:** `test_committed_compile_matches_a_fresh_compile` passes with no change to any committed file under `semantic/databricks/`.
4. **Behavior tests:** Tests pin the tags and the keys for at least one table with a policy tag, one certified table and one table with a foreign key. A test checks the function's output equals what D's compiled output holds, for every table.
5. **Ruling, join-path keys, 2026-12-06:** Two of D's foreign keys, and the primary keys they imply, come from `JOIN_PATH_EDGES` in `databricks/joins.py`, not from the semantic-model relationships, and shared/ cannot import D. A small list in shared/ names each join-path edge that declares a foreign key, by knowledge names only: the table, the column and the referenced table. The shared function reads it with the semantic-model relationships. D's compile takes its constraints from the shared function, so that list is the one source of D's keys. `JOIN_PATH_EDGES` stays in D for its join SQL. A test checks that every edge in `JOIN_PATH_EDGES` that gives a key is in the shared list and the reverse. No knowledge file changes, and no D-only SQL moves to shared/.
6. **Metric names:** The function also takes a metric name. A metric gets the certification tag when its status is `ratified`, as D's compile tags ratified metric views today, and no constraints.
7. **Names:** The function returns knowledge names. D maps them to its own names in its compile.
8. **No N change:** N calls the function in `op/b3-neo-layer-2`, not here.

## Paths

```paths
src/pharma_semantic/shared/
src/pharma_semantic/databricks/common.py
src/pharma_semantic/databricks/compile.py
src/pharma_semantic/databricks/governance.py
src/pharma_semantic/databricks/joins.py
src/pharma_semantic/databricks/uc_metadata.py
```

## Stop line

Stop and report if the diff passes 300 changed lines.
