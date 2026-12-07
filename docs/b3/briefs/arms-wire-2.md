# Brief: arms-wire-2

Branch `op/b3-arms-wire-2`. Track: lane E, fourth branch, of `docs/b3/b3-improved.md`, phase R2. The driver split it from `arms-wire` on 2026-12-06, when that branch reached its stop line. Read `docs/b3/briefs/redesign-common.md` first. Its rules bind this brief.

The branch starts from the tip of `op/b3-arms-wire`. When `arms-wire` merges into `b3`, merge `b3` into this branch. Never rebase.

## Acceptance rules

1. **Rule 10 of `arms.md`, the R5 call generator:** This is `arms-wire` rule 3, as written there.
2. **Logical names in N's tool inputs:** This is `arms-wire` rule 5, as written there. Test it under bench `ResourceNames` and under the defaults. Show that the test fails before the change.
3. **The R5 calls cover G only if G has a data tool to check.** G has `genie_ask` only, by the user's ruling of 2026-12-06, so the generator writes no G calls.

4. **Every offered tool can run [seq M1]:** Rule 12 found that N's agent was offered three tools that returned "no arm N tool by that name". Add one test over `cli._registries` for every arm W, K, D, N and G:
    - (a) every tool in the arm's model-facing tool list reaches a handler with a fake runner, with no "no arm ... tool by that name" error;
    - (b) N's tool names equal the contract's N column, P1 to P8, and D's equal its D column;
    - (c) G's list is exactly `genie_ask`.
    Show it fails on a registry with one handler removed.
    - (d) [seq M1, second] The real run's wiring is tested. One test drives `open_runner` with `neo_graph` and `databricks_backend` monkeypatched, or through the seams the existing `open_runner` tests use. It asserts that `neo_graph` receives a warehouse that is not None, and that runs on the same `dbx` backend. It dispatches N's warehouse `get_reference` through `runner.registries` and checks that the call reaches that backend as the principal. A mutant that drops the warehouse argument in `open_runner` must fail it.
    - (e) Check whether `cmd_dry_run` calls N's warehouse tools. If it does, it needs the same wiring and a test. Say which in the report.
5. **Name the P3, P5 and P6 offline equality tests [seq S1]:** In the report, name the existing offline tests that show N's newly reachable `query_metric`, `trace_supply_exposure` and `shortest_bom_path` handlers give the same spec and SQL as D's.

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
