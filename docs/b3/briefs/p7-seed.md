# Brief: p7-seed

Branch `op/b3-p7-seed`. Track: lane C follow-up, phase R2, as cross-layer rule 13 says. It starts from `b3` and runs in parallel with `arms-wire`. Read `docs/b3/briefs/redesign-common.md` first. Its rules bind this brief.

## Goal

D's DuckDB stand-in in the cross-layer tests holds the warehouse tables that the five warehouse P7 reference sets read. The five `STOP_P7` strict xfails in `tests/pharma_semantic_shared/cross_layer/test_pairs.py` then pass with their marks removed.

## Acceptance rules

1. **Seed from the fixture manifest only:** Build the tables from the seed-42 manifest through the `pharma_data` fixture, never from `data/`. They have the same columns and types as the warehouse tables that D's `get_reference` reads, under the run's `ResourceNames`.
2. **Remove the five marks:** Each of the five warehouse sets passes, with and without a key. Show each failing before the seeding.
3. **The comparison stays strict:** The pair compare is unchanged. A test proves it still fails on a seeded row that differs between D and N.
4. **No production change:** Only test code changes. If a fix to `src/` is needed, stop and report it.
5. **Remove the `STOP_P7` constant** once it has no users.

## Paths

```paths
tests/pharma_semantic_shared/cross_layer/
tests/pharma_semantic_shared/conftest.py
tests/pharma_semantic_shared/test_reference_sql.py
```

## Stop line

Stop and report if the diff passes 400 changed lines.
