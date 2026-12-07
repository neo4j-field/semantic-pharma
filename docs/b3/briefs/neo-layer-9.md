# Brief: neo-layer-9

Branch `op/b3-neo-layer-9`, built by lane C. Cut it from local b3. Every rule, ruling and hard limit in `neo-layer.md`, `neo-layer-2.md` to `neo-layer-8.md` and `redesign-common.md` binds this branch. Contract revision 3.8 gives the reason: lane E's P7 pair test found that N's `get_reference` returns a warehouse set's metadata, while D returns its rows.

## Goal

N's `get_reference` returns a warehouse set's rows, equal to D's, so lane E's P7 cases for the five warehouse sets pass.

## Acceptance rules

1. **Rows:** For a warehouse set, `get_reference` returns the set's rows, read on the warehouse. The columns, their order, the key filter and the row limit are the same as D's compiled reference function for that set in `semantic/databricks/` [contract 3.8, "P7 warehouse sets"].
2. **Binding:** The key runs as a named parameter, never in the SQL text [contract 3.1, "P5 and P6 binding"].
3. **Principal:** It runs as the run's principal, as N's P3, P5 and P6 do. A test shows that a `role` input different from the run's role changes nothing.
4. **Registry:** `get_reference` needs the warehouse for these sets. Move it, or its warehouse half, so the arm wiring gives it a warehouse backend as it does for P3, P5 and P6. An imported set still reads only the graph.
5. **Same output envelope:** The result keys for a warehouse set are the same as for an imported set, so the P7 pair test compares rows alone.
6. **Offline test:** Use the existing fake warehouse. A test checks the SQL N runs for each of the five warehouse sets reads the same columns, filter and limit as D's compiled function.
7. **Tests first, visibly:** Commit each test before its code. Each commit cites contract revision 3.8.

## Paths

```paths
src/pharma_semantic/neo4j/
semantic/neo4j/
tests/pharma_semantic_neo4j/
```

## Stop line

Stop and report if the diff passes 400 changed lines.
