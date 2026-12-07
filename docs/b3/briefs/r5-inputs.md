# Brief: r5-inputs

Branch `op/b3-r5-inputs`. Track: phase R3, after `arms-wire-2` and `p7-seed` merge into `b3`. It starts from `b3` at that point. Read `docs/b3/briefs/redesign-common.md` first. Its rules bind this brief. These are seq's answers to the two R3 questions logged at `b97ae024`.

## Goal

Every R5 call has real input values, chosen offline by a fixed rule from the seed-42 data. An offline test shows that D's and N's handlers reach the same input on every generated call.

## Acceptance rules

1. **[seq M1] A fixed offline rule picks the values:**
   - The rule runs on the seed-42 `data_dir` fixture, never on `data/` and never live.
   - For each input column, take the first value in sort order that gives a non-empty result.
   - P5's `supplier_id` and `material_id` come from one row of the query's own join, so the pair matches.
   - P6's `material_id` and `finished_good` come from a pair that has a BOM path.
   - A filter value is a value of that column as the dimension renders it. DATE_TRUNC dimensions use the shared date format.
   - The values go in a file under `runs-local/`, which git ignores. The file is never committed. Running the rule twice gives byte-identical files, and a test shows that.
   - [seq E2] For a P3 filter, take the value from the metric's own source rows, after the metric's own WHERE if it has one. A filter on that value is then non-empty by construction, and the metric view need not run offline. P5 and P6 run over the query's own join on the fixture data.
   - [seq E1, must] A test asserts that the fixture's manifest hash equals the manifest hash that the R5 plan pins, the one `check_manifest` checks live.
   - `r5_calls.py` reads the values file and writes the values into the calls. It no longer writes empty strings or `!= ''` filters.
2. **[seq M3] The handlers reach the same input:** For each of the 32 generated calls, with the rule 1 values, run D's handler and N's handler against recording fake backends. Assert that they reach the same normalised input:
   - **P3:** the same metric, dimensions and filters, as parsed from the shared spec. A filter value on a DATE_TRUNC dimension is the same string on both sides.
   - **P5 and P6:** D's inlined arguments equal N's bound parameters. An empty or missing optional input is handled the same way on both sides.
   - Show the test fails with one side's input handling changed, for example a dropped filter or a reformatted date.
3. **[seq S1, should] Rows for P5 and P6:** If `p7-seed`'s DuckDB stand-in makes it cheap, compare rows for P5 and P6 over DuckDB. Skip P3; DuckDB cannot run the metric view. If it is not cheap, say so in the report.
4. **No values in model-facing artifacts:** The values file is never read by any arm's tools, prompts or descriptions. A test shows the arm registries do not import or open it.
5. **No production change outside the paths block.** If `src/` needs a change, stop and report it.

## Out of scope

- R5's run-time behaviour, seq M2, belongs to the R5 runner, not this branch:
  - R5 reports each call's row count.
  - A call that is empty on both sides passes only as weak, and the count of weak passes is disclosed.
  - If a seed value returns no rows live, R5 stops that call and reports it.
  - R5 never picks a new value at run time.
  - [seq E1] Before any call, R5 checks that the values file's sha256 equals pre-registration 3's, and stops if not.
- The values file's sha256 is recorded in pre-registration 3 by the driver, not by this branch.

## Paths

```paths
scripts/b2/r5_calls.py
tests/scripts/
tests/pharma_eval/
tests/pharma_semantic_shared/cross_layer/
tests/pharma_semantic_shared/conftest.py
```

## Stop line

Stop and report if the diff passes 400 changed lines.
