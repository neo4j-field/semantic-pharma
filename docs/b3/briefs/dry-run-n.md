# Brief: dry-run-n

Branch `op/b3-dry-run-n`. Track: phase R3, from arms-wire-2 rule 4 (e). It starts from `b3` after `arms-wire` and `arms-wire-2` merge. Read `docs/b3/briefs/redesign-common.md` first. Its rules bind this brief.

## Goal

The dry run exercises arm N the way a live run wires it. Today `cmd_dry_run` configures no Neo4j graph, so every N tool returns "no Neo4j graph is configured". The dry run then proves nothing about N, for the graph tools or the warehouse tools.

## Acceptance rules

1. **Same wiring as the live run:** `cmd_dry_run` configures N with a fake graph and `neo_warehouse` over the dry run's fake SQL backend, the same way `open_runner` does. Prefer one shared helper that both paths call, so they cannot drift.
2. **A test of the dry run:**
   - In a dry run, every N tool that `DryRunLLM` calls reaches its handler. No call returns "no Neo4j graph is configured" or "no arm N tool by that name".
   - N's warehouse tools reach the dry run's fake SQL backend.
   - Show the test fails before the change, and with the warehouse dropped from the dry run's wiring.
   - [seq E1, must] The test cannot pass with nothing tested. It asserts the dry run made at least one N graph call and at least one N warehouse call, such as `get_reference` on a warehouse set, and that the fake SQL backend logged the warehouse call. If `DryRunLLM`'s script calls no warehouse tool today, extend it by one call in `fakes.py`.
   - [seq E2, should] The dry run's fake graph returns fixture rows rather than raising, so N's graph tools give envelopes with no error. If no fixture graph can be reused cheaply, say so in the report, and assert only that the warehouse calls give error None.
3. **No live calls:** The dry run stays offline. A test shows that it opens no Neo4j driver and no Databricks connection.
4. **No other change:** Only the wiring changes. Tool texts, registries and the live run's behaviour stay as they are; `test_open_runner_gives_n_the_run_warehouse` still passes.

## Paths

```paths
src/pharma_eval/agent/cli.py
src/pharma_eval/agent/arm_adapters.py
src/pharma_eval/agent/fakes.py
tests/pharma_eval/
```

## Stop line

Stop and report if the diff passes 200 changed lines.
