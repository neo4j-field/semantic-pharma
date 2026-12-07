# Brief: arms-wire-2

Branch `op/b3-arms-wire-2`. Track: lane E, fourth branch, of `docs/b3/b3-improved.md`, phase R2. The driver split it from `arms-wire` on 2026-12-06, when that branch reached its stop line. Read `docs/b3/briefs/redesign-common.md` first. Its rules bind this brief.

The branch starts from the tip of `op/b3-arms-wire`. When `arms-wire` merges into `b3`, merge `b3` into this branch. Never rebase.

## Acceptance rules

1. **Rule 10 of `arms.md`, the R5 call generator:** This is `arms-wire` rule 3, as written there.
2. **Logical names in N's tool inputs:** This is `arms-wire` rule 5, as written there. Test it under bench `ResourceNames` and under the defaults. Show that the test fails before the change.
3. **The R5 calls cover G only if G has a data tool to check.** G has `genie_ask` only, by the user's ruling of 2026-12-06, so the generator writes no G calls.

## Paths

```paths
scripts/b2/r5_calls.py
tests/scripts/
tests/pharma_eval/
src/pharma_eval/agent/arm_adapters.py
src/pharma_eval/agent/arm_tools.py
src/pharma_eval/agent/registry.py
src/pharma_semantic/shared/tool_contract.py
tests/pharma_semantic_shared/cross_layer/
```

## Stop line

Stop and report if the diff against `op/b3-arms-wire` passes 400 changed lines.
