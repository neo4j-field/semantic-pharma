# Brief: certified-tiebreak

Branch `op/b3-certified-tiebreak`. Track: phase R3 of `docs/b3/b3-improved.md`. It starts from `b3` at the commit that adds this brief. Read `docs/b3/briefs/redesign-common.md` first. Its rules bind this brief. The rules come from seq's ruling of 2026-12-07, option (a), on the tie found in the `r5-inputs` review.

## Goal

The two certified queries, `trace_supply_exposure` and `shortest_bom_path`, pick the same row every time, on every engine. `via_material` always matches the path it is reported with. D and N run the same certified text, so one fix covers both arms.

## Acceptance rules

1. **[seq M1] A total tie-break:** Every `MIN_BY` or `MAX_BY` pick in both files orders by depth first, then by the path itself. One example is `MIN_BY(w.path, STRUCT(w.depth, w.path))`. If the path is joined into a string instead, the separator must be a character that no material id can hold, and a test shows that against the fixture's ids. The SQL must still run on Databricks SQL and on the DuckDB stand-in the cross-layer tests use. If one form cannot run on both, stop and report.
2. **[seq M2] `via_material` comes from the chosen path:** In `trace_supply_exposure`, `via_material` is the first element of the chosen `example_path`, not a separate pick. The path always starts at the start material.
3. **[seq S1] Total row order:** The final `ORDER BY` of `trace_supply_exposure` adds `ndc11`, `ndc_dashed` and `ended` after its current columns, so no two output rows tie.
4. **[seq M3] The test fails without the fix:** Run on the DuckDB stand-in with seeded tied rows.
   - Load the tied rows in two different insertion orders. Both runs must return the same row, equal to the expected smallest path.
   - Assert `via_material == example_path[0]` on every row.
   - Show each of these mutants fails a test, then revert it:
     - the pick goes back to `MIN_BY(w.path, w.depth)`;
     - `via_material` goes back to its own pick;
     - one of the added `ORDER BY` columns is dropped.
5. **[seq M4] Compiled outputs match a fresh build:** Every committed file that embeds the certified text is rebuilt with the existing compile commands, never edited by hand. That includes the Genie serialized space, the D metadata and the N snapshot, wherever the text appears. The existing "committed equals fresh build" tests pass. Report the sha256 of each rebuilt file.
6. **No other change:** No tool, description, knowledge file or arm code changes. If the compiled descriptions change beyond the certified text, stop and report.

## Out of scope

- R5's compare for P5 and P6 moves to full rows once this merges. The driver records that, with the stable-column fallback, in pre-registration 3.
- seq reruns the R3 leak check on the merged tip.

## Paths

```paths
semantic/shared/certified/trace_supply_exposure.sql
semantic/shared/certified/shortest_bom_path.sql
semantic/databricks/
semantic/neo4j/snapshot/
tests/pharma_semantic_databricks/test_certified.py
tests/pharma_semantic_neo4j/tools/test_certified_tools.py
tests/pharma_semantic_shared/cross_layer/
tests/pharma_eval/test_supply_demo_fence.py
```

The driver added the fence test on 2026-12-07 under the "Layer pins" ruling. Only its `ARM_D_LAYER` constant may change, set to the snapshot that a fresh compile on this branch prints.

## Stop line

Stop and report if the diff passes 400 changed lines, not counting rebuilt compiled files.
