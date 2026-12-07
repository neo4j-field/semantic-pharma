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

## Rulings on the first stop report

11. **Paths:** `databricks/joins.py` and `databricks/common.py` join the paths. Move `sql_str`, `uc_table` and a shared error base into the shared module, and `common.py` re-exports them. Move the edge data, `JoinEdge`, `JOIN_PATH_EDGES` and the relationship-edge builder, to shared. D keeps its own properties and the manifest check in `join_edges`. N builds the edges with the shared function. The knowledge files do not change.
12. **Set-name and key expressions:** The shared builder takes the set-name and key expressions. D passes `get_reference.set_name` and `get_reference.key`, so no compiled byte changes. N passes `:set_name` and `CAST(:key AS STRING)`, both bound as named parameters. The cast makes a no-key call a typed STRING NULL, because the connector sends `None` untyped (rule 15, seq's review of `20b08e3b`). The rule 1 test allows exactly those two swaps plus the ResourceNames mapping, and anything else fails it. This revises seq's M1 nit, and seq has been told.
13. **D's handler:** `uc_get_reference` gets its own branch in D's `tools.py`, which calls the shared normaliser. For an unknown set it gives N's error text and runs no SQL. It also stops writing inputs into the SQL text: `set_name` and `key` go to the function as named parameters, as contract 3.1 says for P5 and P6 [contract 3.1, seq 3.1 M1]. Update the injection test at `test_tools.py` to the new behavior.
14. **Rule 1 test source:** The test takes D's branch from a fresh compile, through `compile_functions` and `function_statements`, from the same build `test_committed_compile` uses.

15. **NULL key [seq check 1]:** An empty or missing key binds `:key` as a typed STRING NULL, never an untyped NULL. A test checks that a no-key call's parameter list holds `key` with type STRING and no value, on N and on D's handler.
16. **One set list [seq check 2]:** Both sides take the known-set list and the unknown-set error text, including its sorted "known sets" list, from the same shared spec. A test checks that the `reference_sets` names in N's offline load plan equal that spec's names.
17. **Same envelope [seq check 3, contract 3.9]:** N returns D's envelope for every set, warehouse and imported: `function` through the term map, `columns` `[set_name, key_value, row_json]`, `rows` with `row_json` as JSON text, `row_count` and `truncated`. The imported sets change from a list of decoded rows to this shape. N's P7 result holds the same fields as D's, after the term map. It never adds the SQL text or any field D lacks, so the agent never sees the join on N only. A test compares the two envelopes' keys for a warehouse set and an imported set.

18. **One row_json serializer [contract 3.9, seq M1]:** Move the function `reference_load.py` uses to write `row_json` into `pharma_semantic.shared`, and have `reference_load.py` call it. N's imported sets write `row_json` with it, so the text is byte-equal to D's. No compiled byte or snapshot may change. A test checks that both sides' `row_json` texts are equal for one imported set.

- **Cross-layer xfails:** Once lane E has merged, remove the strict xfails in `tests/pharma_semantic_shared/cross_layer/test_pairs.py` that name this branch, and only those. Each removed case must pass.

## Paths

```paths
tests/pharma_semantic_shared/cross_layer/test_pairs.py
tests/pharma_semantic_shared/cross_layer/sides.py
tests/pharma_eval/test_supply_demo_fence.py
src/pharma_semantic/neo4j/
src/pharma_semantic/shared/
src/pharma_semantic/databricks/functions.py
src/pharma_semantic/databricks/joins.py
src/pharma_semantic/databricks/reference_load.py
src/pharma_semantic/databricks/common.py
src/pharma_semantic/databricks/tools.py
tests/pharma_semantic_shared/test_reference_sql.py
tests/pharma_semantic_shared/test_shared_helpers.py
tests/pharma_semantic_databricks/
semantic/neo4j/
tests/pharma_semantic_neo4j/
```

## Stop line

Stop and report if the diff passes 700 changed lines. Moved lines count, so report how many of them are moves.

## Review fixes, seq on `20b08e3b`

19. **row_json over every imported set [seq M2]:** `test_both_sides_write_the_same_row_json` is parametrized over all six `IMPORTED_SETS`, not only `approved_substitutes`. Each case must pass.
20. **Layer pin [steps.md "Layer pins"]:** The `reference_imported` change in `semantic/neo4j/tools.cypher` moves `ARM_N_LAYER` in `tests/pharma_eval/test_supply_demo_fence.py`. Update that constant only, in one commit that cites the "Layer pins" line. `ARM_D_LAYER` stays as it is.
21. **Lane E's call check [lane E review N1]:** On lane E's branch, the test warehouse `BranchExecutor` in `tests/pharma_semantic_shared/cross_layer/sides.py` asserts that D's handler sent the set and key as SQL literals, with no bound parameters. This branch's D handler binds named parameters instead. When this branch merges b3 after lane E, update that check to the bound form. It must assert three things:
    - the statement holds the parameter markers;
    - `set_name` and `key` are bound;
    - a no-key call binds a typed STRING NULL.

    A wrong set, a wrong key or a stray parameter must still fail it. The reviewer gave two more conditions in round 2 of the lane E review:
    - The check compares the exact statement and the exact parameter dict against the normalised key, where an empty key is `None` (contract S1).
    - `BranchExecutor` runs the branch with the parameters it receives, not with its own copies.

    Change nothing else in `sides.py`.

## Lane C review, 2026-12-06

The lane C review of `20b08e3b` found MUST 2, SHOULD 2 and NIT 4. The review file's sha256 is `b338a3b5…`. MUST 1, the arm N layer pin, is already fixed by rule 20 at `903f3121`.

22. **No join in N's stamp [review MUST 2; revised after seq's STOP, R1 to R4 agreed]:** On a warehouse reference set, the model must never see the join, through `result` or through `meta`. The audit record still keeps the statement that ran. No `pharma_semantic` name may reach N's model or N's `meta.sql`: N is fenced from that name, and the auditor reads every call's `meta.sql`.
    - **R1, term map:** Add one row to `tool_contract.py`'s term map. D's `pharma_semantic.tools.get_reference`, after ResourceNames, maps to N's `get_reference`. N's P7 `function` is `get_reference`.
    - **R2, model-hidden field:** `SqlStatement` and `StatementStamp` get an optional `shown: str | None`, which defaults to `None`.
      - `ToolResult.model_view()` returns `to_dict()` with each `meta.sql` entry's `sql` replaced by `shown` when `shown` is set, and with the `shown` key dropped.
      - `to_dict()` keeps both `sql` and `shown` [seq C1].
      - For a warehouse set, N's stamp has `sql` set to the real SELECT, run as the principal. Its `shown` is the mapped call, `SELECT * FROM get_reference(:set_name, CAST(:key AS STRING))`.
      - Only N's P7 warehouse stamp ever sets `shown` [seq C2].
    - **Tests:** For every warehouse set, with and without a key, N's `model_view()` holds no `JOIN` and no source table name of the set. Its `meta.sql` text equals D's for the same input after the term map [seq S1]. D's side comes from D's own handler, with a fake executor if D's stand-in has no warehouse tables. `to_dict()` still holds the real SELECT.
    - Do not change `loop.py`. `arms-wire` switches the loop to `model_view()` alongside rule 12 (R3).
23. **Test gaps [review SHOULD 1, SHOULD 2, NIT 1]:**
    - Rule 4: a test on N's imported sets that kills the reviewer's mutants N4 (cut before the key filter) and N10 (sort on `row_json` before the key).
    - Rule 18: a test with a row that is not ASCII, which kills mutant R1, the old ASCII-escaping serializer.
    - `reference_input`: tests for a key that is not a string and for an empty `set_name` (mutants S4 and S10).
24. **Later [review NITs 2 to 4]:** The dead `reference_sets` Cypher statement is already on the Later list. Rule 9's commit order and the `sql_str` backslash test (S13, older than this branch) go to Later. The N graph needs a reload before any live step, because of `ensure_ascii=False`. That is an R3 item.
25. **The P7 graph fake follows rule 4 [builder report after the b3 merge]:** `PairGraph._reference_imported` in `sides.py` still follows the old Cypher, with `key` and `limit` parameters and an `ordinal` column. Update it to the rule 4 shape. It takes exactly `{"setName": ...}` and fails on a missing or extra parameter. It returns `keyValues` and `data` for that set's rows only, in stored order. It does no key match, sort or cut, so that the order and cut in `tools.py` are what the pair test checks. Change nothing else in `sides.py` beyond this rule and rule 21.
26. **Withdrawn [seq STOP]:** D's full name in N would raise an auditor fence flag on every N warehouse call. Rule 22 R1 sets N's `function` to `get_reference` through the term map. Change the local rule 26 commit with a new commit on top, and keep the marks that `08474dfb` removed off.
27. **Auditor test [seq M3, R4]:** Run the real `Auditor` over a fake N transcript holding one warehouse P7 call, both with and without a key, and assert zero fence flags. If the auditor uses `history_calls`, the real statement must match and add no unexplained history row. Add the matching D case.

## Fix round report, `103dcdf9`, 2026-12-06

28. **Shown text [builder decision]:** N's `shown` text is `SELECT * FROM get_reference(CAST(:set_name AS STRING), CAST(:key AS STRING))`. It matches D's statement after the term map. Rule 22's literal was a driver error, and the equality test is what binds.
29. **The term map follows the run's names [builder finding]:** The rule 22 R1 row maps only the default catalog name. Under bench names, D's stamp names the bench catalog. Live R5 compares pairs under the names the run uses, so the row must come from the ResourceNames in use, not from the default.
    - Add a test that runs the R2 equality and the `function` compare under a bench `ResourceNames`.
    - Under the same bench names, `test_n_envelope_names_no_semantic_catalog` must also hold: N's envelope names neither the bench catalog nor the default one. The auditor fence checks physical names [seq].
    - Show the test fails on `103dcdf9`.
    - If the change needs a file outside the paths block, stop and report.
30. **Stop line [driver ruling]:** Changed lines count insertions plus deletions, as for lane E. The branch was at 1441 at `903f3121` and is at 1800 at `103dcdf9`, against the 1450 line. The fix round came from review and seq MUSTs, so it is waived up to 1900. Rule 29 must stay under that.

## Round 2 review, `103dcdf9`, 2026-12-06

The lane C reviewer gave FINDINGS, with MUST 0, SHOULD 1 and NIT 2. The review file's sha256 is `bc920fe3…`. All round 1 findings are closed, and 19 of 20 mutants were killed.

31. **Only N's P7 stamp sets `shown` [SHOULD R2-1]:** Mutant W10 makes every N warehouse tool set `shown`, and no test fails.
    - Add a test that a non-P7 N warehouse call, such as `query_metric`, stamps `shown=None`, and that its `model_view()` equals its `to_dict()`.
    - Show that W10 fails it.
32. **`test_shared_helpers.py` [NIT R2-1, driver ruling]:** The file is added to the paths block. It tests the shared `SqlStatement` helper, so it belongs there.
33. **Error text on the failure path [NIT R2-2]:** A failed warehouse statement's error text reaches `model_view()` unchanged, and it can name a source table. It goes on the Later list as an R3 item, to be settled before any live run. The fix belongs to whichever branch owns the error envelope. This branch does not change it.
    - When it is settled, seq requires three things. N's error text never names the semantic catalog, under default and bench names. For the same warehouse failure, D and N show the same error class after the term map, or the difference is disclosed. The fix goes through `model_view()`, so the log keeps the raw text. A source-table name is not a fence breach, because N may read the data catalog. It is a parity question.

34. **Rule 31 done at `d387b921` [driver ruling]:** The test is `test_query_metric.py::test_a_non_p7_call_stamps_no_shown_text`. It compares `model_view()` with `to_dict()` less the `shown` key, because `model_view()` always drops that key. This is accepted. The test asserts `shown` is None, so it kills the reviewer's W10 form (`shown or 'x'`) as well as the builder's two forms.

