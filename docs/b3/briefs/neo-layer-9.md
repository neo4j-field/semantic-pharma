# Brief: neo-layer-9

Branch `op/b3-neo-layer-9`, built by lane C. Cut it from local b3. Every rule, ruling and hard limit in `neo-layer.md`, `neo-layer-2.md` to `neo-layer-8.md` and `redesign-common.md` binds this branch. Contract revision 3.8 gives the reason: lane E's P7 pair test found that N's `get_reference` returns a warehouse set's metadata, while D returns its rows.

## Goal

N's `get_reference` returns a warehouse set's rows, equal to D's, so lane E's P7 cases for the five warehouse sets pass.

## Acceptance rules

1. **Same SELECT [contract 3.8, seq M1]:** Move the code that builds a reference set's warehouse branch of D's `get_reference` function, from `src/pharma_semantic/databricks/functions.py`, into a new module under `src/pharma_semantic/shared/`. D's compile calls it there. N's `get_reference` calls the same code for a warehouse set and runs the result. N never rebuilds the JSON, the casts or the key filter in Python. A test checks, for each of the five warehouse sets, that N's SQL equals the matching branch of D's compiled `tools.get_reference` after the ResourceNames mapping. The test allows exactly one other difference: D's branch reads the key as `get_reference.key`, and N binds it as a named parameter. Any other drift between the two texts fails it [seq M1 nit].
2. **Compiled output unchanged:** The move changes no compiled byte. `test_committed_compile` passes with no recompile, and the snapshot does not move.
3. **Scope [seq M2]:** N's statement holds only the asked set's branch and never names the semantic catalog. Imported sets still read only the graph. A test checks both.
4. **Inputs [seq S1]:** One shared function normalises `set_name` and `key`, and both D's `uc_get_reference` handler and N call it. An empty key counts as missing, so it applies no key filter. Both sides give the same unknown-set error text. Rows order by set name, key value and row JSON, and the row limit and the cut flag apply after the order. Tests cover an empty key, an unknown set and a cut result on both sides.
5. **Binding:** The key runs as a named parameter, never in the SQL text [contract 3.1].
6. **Principal:** It runs as the run's principal, as N's P3, P5 and P6 do. A test shows that a `role` input different from the run's role changes nothing.
7. **Registry:** N's `get_reference` gets a warehouse backend for these sets, as P3, P5 and P6 have.
8. **Same output envelope:** The result keys for a warehouse set are the same as for an imported set, so the P7 pair test compares rows alone.
9. **Tests first, visibly:** Commit each test before its code. Each commit cites contract revision 3.8 and seq's item.
10. **Report:** Give the node ids of the rule 1 and rule 3 tests. The driver sends them to seq.

## Paths

```paths
src/pharma_semantic/neo4j/
src/pharma_semantic/shared/
src/pharma_semantic/databricks/functions.py
src/pharma_semantic/databricks/tools.py
tests/pharma_semantic_shared/test_reference_sql.py
tests/pharma_semantic_databricks/
semantic/neo4j/
tests/pharma_semantic_neo4j/
```

## Stop line

Stop and report if the diff passes 500 changed lines.
