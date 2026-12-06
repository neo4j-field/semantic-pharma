# Brief: arms

Branch `op/b3-arms`. Track: lane E of `docs/b3/b3-improved.md`, phase R2. The driver wrote this brief on 2026-12-06. Read `docs/b3/briefs/redesign-common.md` first. Its rules bind this brief. Lane E merges last, after lanes A to D.

**Split, 2026-12-06:** Lane E is split into three branches, because one branch would pass the stop line. `op/b3-arms`, this brief, ships rules 3, 4, 5, 6 and 9 only, and merges as soon as it is reviewed. `op/b3-cross-layer` ships rules 1, 7 and 8, after lanes B and C, under `cross-layer.md`. `op/b3-arms-wire` ships rules 2 and 10, arm G in the records and the removal of arm T, after lanes A to D, under `arms-wire.md`. The rules below stay the single list.

## Goal

Lane E owns the harness. It wires arms W, K, D, N and G to the contract, and writes the tests that hold D and N to equal tools, equal descriptions and equal prompts.

## Acceptance rules

1. **Schemas:** `src/pharma_semantic/shared/tool_contract.py` holds every tool schema the contract lists: P1 to P8 on both sides and `genie_ask`. P2's D tool is `uc_describe_object`. The descriptions come from lanes B and C's reports.
2. **Arms:** `eval/config/arms.yaml` defines W, K, D, N and G, and arm T is gone.
   - D has P1 to P8 on the D side, each with `mirrors:` naming its N tool, and no `genie_ask`.
   - N has P1 to P8 on the N side, wired through `neo_tool` to lane C's entry points.
   - G has `genie_ask` only.
   - Remove T from every eval plan or test that names it. Change no other part of a plan.
3. **The base-tool switch:** An arm can have no base tools. G uses it, so G has no `list_tables`, `describe_table` or `run_sql`. W, K, D and N keep their base tools. The switch must reach G's prompt too: `_tool_paragraph` starts from `BASE_TOOL_SCHEMAS` today, so G's tool lines must hold only `genie_ask` [seq's N2].
4. **G's prompt, contract M3:** G's prompt is the base text with the "same SQL tool" sentence and the "Queries are read-only" rule replaced by the contract's fixed sentence. A test checks the exact text, and that G's tool lines hold only `genie_ask`.
5. **G's identity:** `genie_ask` runs as the question's role principal, as `src/pharma_eval/agent/genie.py` does for D today.
6. **D's `run_sql` refusal, contract M1:** D's `run_sql` refuses the metric views and the certified functions, like W's and N's `run_sql` refuse semantic-layer statements today. A test covers a metric view read and a certified function call.
7. **Cross-layer tests, contract P1 to P8:** One test per pair runs both sides on the same fixture inputs and checks the pair's "equal when" rule.
   - P1 checks equal knowledge key sets. P2 checks equal output after the term map. P4 covers a direct match, a chain of 2, a chain of 3, a tie and the no-path error.
   - P3 checks that both sides compile from the same shared spec. P5 and P6 check that D's function body, the shared SQL file and N's node text are the same SQL after whitespace normalizing. P7 and P8 keep today's tests.
   - Write them first, against the contract, and commit them failing. They pass once you rebase on lanes B and C.
8. **Description and prompt tests, contract S5:** Each pair's descriptions are equal after the four-row term map, and any other difference fails. The base tool descriptions are the same for every arm that has them. No description names `MEASURE()` or Cypher.
9. **Memory writes, contract S4:** A test checks that every B3 plan file under `eval/plans/` leaves `memory_writes` off.
10. **The R5 call generator, contract M2:** A new script, `scripts/b2/r5_calls.py`, writes the R5 equality calls from the shared metric specs and the certified query inputs only: per metric, one call with no dimension, one with one declared dimension and one with one declared filter, and one call each for P5 and P6. It writes them as YAML to a path given as its one argument, and a test checks its output on fixture specs. It runs nothing live. The driver commits its output before R5.

## Paths

```paths
eval/config/arms.yaml
eval/plans/
src/pharma_semantic/shared/tool_contract.py
src/pharma_eval/agent/arm_adapters.py
src/pharma_eval/agent/arm_tools.py
src/pharma_eval/agent/base_tools.py
src/pharma_eval/agent/config.py
src/pharma_eval/agent/genie.py
src/pharma_eval/agent/loop.py
src/pharma_eval/agent/prompts.py
src/pharma_eval/agent/registry.py
src/pharma_eval/agent/sql_guard.py
scripts/b2/r5_calls.py
```

- **`prompts.py`:** Do not touch `KNOWLEDGE_OPEN_GAPS`, K's text or the code that builds K's text. Lane A owns them [N4].
- **Cross-layer tests:** Put them under `tests/pharma_semantic_shared/cross_layer/`.
- **`eval/plans/`:** Only remove arm T, and only where a test needs it. The driver rewrites the plans in phase R6.

## Stop line

Stop and report if the diff passes 700 changed lines. Lane E holds the most tests, so its line is higher.
