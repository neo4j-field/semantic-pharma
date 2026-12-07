# Brief: n-pin-inputs

Branch `op/b3-n-pin-inputs`. Track: the n-pin-certified review note and seq's ruling of 2026-12-07 (M1, M2). The knowledge YAML and the metric specs also go into the arm N graph, and no pin covers them. This pin lands before pre-registration 3, and R5 names a tip that includes it. Cut it from `b3` at c47ea145 or later. Read `docs/b3/briefs/redesign-common.md` first. Its rules bind this brief.

## Goal

`ARM_N_LAYER` covers every repo file that `pharma-neo build` reads. That means the `.cypher` files, the certified SQL, the knowledge YAML and the metric specs. It does not cover `data/`, which `guard.require_data()` and the manifest pin in `contracts/tables.json` already cover. The set of files comes from the build itself, not from a hand list, so a new input breaks a test instead of slipping past the pin.

## Acceptance rules

1. **The wider digest:** The arm N digest in `tests/pharma_eval/test_supply_demo_fence.py` covers every input the build reads from the repo outside `data/`. The framing stays as it is: sorted repo-relative paths, then path, a zero byte, the bytes and a zero byte, with the no-zero-byte assert. `ARM_N_LAYER` is set to the fresh value. The comment names this brief.
2. **The inputs come from the build [seq M1]:** A test runs the offline N build on fakes, with no Neo4j and no network. It records each file under the repo root that the build opens. It fails if any opened file outside `data/` is not in the digest's file set. Use the build's real entry points with a fake driver or session. Do not reimplement the build. If the build cannot run offline without a new fake, stop and report the smallest fake it needs.
3. **D is checked, not assumed [seq M2]:** A test changes one byte in a knowledge field that arm N's build uses, in a copy under `tmp_path`. It compiles the D layer from that copy, the way the `compiled` fixture does, and checks whether D's `layer_snapshot` moves.
   - **If it moves:** Assert that it moves.
   - **If it does not move,** because the compile doesn't emit that field: Assert that it does not move. The docstring says D never reads that field, so this is expected and D is not widened.
   - **If a field D does read leaves the snapshot unchanged:** Stop and report it. That is a hole in D's pin.
4. **Mutants:** Show that each of these fails a test, then revert it:
   - one knowledge YAML byte changed, which must fail the fence test;
   - one metric spec byte changed, which must fail the fence test;
   - the knowledge glob dropped from the digest;
   - a new input file read by the build and left out of the digest. Show the rule 2 test fails, then revert.
5. **No other change:** The N build, the D compile, `ARM_D_LAYER` and the tools stay as they are.

## Paths

```paths
tests/pharma_eval/test_supply_demo_fence.py
tests/pharma_eval/test_n_layer_inputs.py
```

## Stop line

Stop and report if the diff passes 150 changed lines.
