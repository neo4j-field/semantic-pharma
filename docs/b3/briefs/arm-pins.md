# Brief: arm-pins

Branch `op/b3-arm-pins`. Track: phase R3 of `docs/b3/b3-improved.md`, the `B3_ARM_PINS` item [seq 3.9 S1]. The driver wrote this brief on 2026-12-07. The plan gives the item to lane E. Lane E's builder is on `dry-run-n`, so the driver moved it to a free builder. Read `docs/b3/briefs/redesign-common.md` first. Its rules bind this brief.

## Goal

After R3, a change to any B3 arm's system prompt or `arms.yaml` entry fails CI. An R4 or R5 fix then has to update the pins in the open, and that triggers the M8 rerun.

## Acceptance rules

1. **The pins:** `tests/pharma_semantic_databricks/test_tools.py` gains `B3_ARM_PINS` for W, K, D, N and G, in the same shape as `B2_ARM_PINS`: each arm's `(sha256 of system_prompt(arms[arm].prompt), sha256 of json.dumps(entry, sort_keys=True))`. Take the values from your base. Put a one-line comment above it naming the base commit and this brief.
2. **The test:** One test, in the same form as `test_the_b2_arms_are_pinned`, asserts the computed pins equal `B3_ARM_PINS`. `B2_ARM_PINS`, its test and the B2 hash comment stay unchanged. If W's B3 pin equals its B2 pin, say so.
3. **Every arm is pinned:** A second assert checks that the pinned arms are exactly the arms `arms.yaml` defines. An arm added or removed later then fails.
4. **Mutants:** Show each of these fails the test, then revert it:
   - one character changed in D's system prompt;
   - one tool removed from N's `arms.yaml` entry;
   - a sixth arm added to `arms.yaml`.
5. **No other change:** No src, prompt or `arms.yaml` change.

## Paths

```paths
tests/pharma_semantic_databricks/test_tools.py
```

## Stop line

Stop and report if the diff passes 60 changed lines.

## Note for the driver

`dry-run-n` and `r5-inputs` change neither prompts nor `arms.yaml`. Before the merge, the driver checks `git diff <pins base> b3 -- eval/config/arms.yaml src/pharma_eval/agent/prompts.py` is empty, or rebuilds the pins.
