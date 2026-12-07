# Brief: arm-runtime-inputs

Branch `op/b3-arm-runtime-inputs`. Track: the n-pin-inputs review MUST-1 and seq's ruling of 2026-12-07, option (a) widened to every arm. Cut it from `b3` only after `op/b3-n-pin-inputs` merges. The driver says when. It merges before pre-registration 3, and R5 names a tip that includes it. Read `docs/b3/briefs/redesign-common.md` and `docs/b3/briefs/n-pin-inputs.md` first. Their rules bind this brief.

## Why

The review found that one `tables[i].table` key in `warehouse_metadata.yaml` moves N's build plan but no part of D's `layer_snapshot`. D's runtime tools read `semantic/shared/knowledge` and `contracts/tables.json` straight from the repo, and `ARM_D_LAYER` covers compiled output only. So the D agent could see different data during the batch while no D pin moves. The same gap can exist wherever any arm's prompt builder or tool handler reads the repo at run time.

## Acceptance rules

1. **Runtime inputs for every arm [seq M1]:** For each arm in `arms.yaml`, which is W, K, D, N and G, one test runs that arm's full system prompt build and every tool handler in its registry, offline on fakes. It records each repo file opened and fails on any file outside that arm's pins. Use the real prompt builder and the real handlers with fake SQL, Neo4j and Genie backends. Do not reimplement them. If a handler cannot run offline without a new fake, stop and report the smallest fake it needs.
2. **The pins:** Choose one of two shapes. Either each arm gets its own digest, `ARM_<X>_INPUTS`, or one shared `RUNTIME_INPUTS` digest is used with a per-arm file list. Keep the framing of the arm N digest: sorted repo-relative paths, then path, a zero byte, the bytes and a zero byte, with the no-zero-byte assert. `contracts/tables.json` goes in wherever any arm reads it. `data/` stays out, because `guard.require_data()` covers it. The comment names this brief.
3. **A fresh subprocess per trace [seq M2]:** Each trace runs in a new interpreter, with the audit hook installed before any import, so no cache and no import-time read hides an input. Use the helper n-pin-inputs added. Move it into a shared test module if two files need it. Pass `stdin=subprocess.DEVNULL` and a timeout.
4. **Coverage of the handlers:** The test takes the handler list from each arm's registry, not from a hand list. It fails if a registered handler was not called in the trace.
7. **Whole folders, not one trace [seq M1, 2026-12-07]:** A handler can read different files for different arguments. Examples are a reference set, a certified query, or a metric. So the pins cover each folder an arm reads by glob, such as `semantic/shared/knowledge/**` or the reference JSON folder. They do not cover only the files one trace opened. The trace then has to show only that no read falls outside the pinned globs.
8. **Success paths only [seq M1]:** Each handler is called with arguments that reach its success path. The test asserts that each call returned a non-error result, so an early input error cannot pass as a read.
9. **Setup is traced too [seq S1]:** Each arm's trace starts at the runner's real setup for that arm, on fakes. That is `cli.open_runner` or the `arm_adapters` configure path. The prompt build and the handlers come after it. The setup then catches config reads such as `arms.yaml`, `principals.yaml` and the model settings. A file `B3_ARM_PINS` already pins, such as `arms.yaml`, is named in the docstring and is not pinned twice.
5. **Mutants:** Show that each of these fails a test, then revert it:
   - one byte of a D runtime-only input changed, using the reviewer's `tables[i].table` case;
   - one byte of `contracts/tables.json` changed;
   - one arm's tool handler skipped in the trace;
   - a new repo file read by one handler and left out of the pins.
   - a handler called with arguments that return an error before any read [seq M1].
6. **No other change:** The arm code, the prompts, `ARM_D_LAYER`, `ARM_N_LAYER` and `B3_ARM_PINS` stay as they are. This branch only adds pins and tests.

## Paths

```paths
tests/pharma_eval/test_supply_demo_fence.py
tests/pharma_eval/test_n_layer_inputs.py
tests/pharma_eval/test_arm_runtime_inputs.py
tests/pharma_eval/input_trace.py
```

## Stop line

Stop and report if the diff passes 300 changed lines.
