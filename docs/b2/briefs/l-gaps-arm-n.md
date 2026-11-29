# Brief: l-gaps-arm-n

**Track:** L, B-8 part 2, the one-sided gaps on arm N. **Branch:** `wp/l-gaps-arm-n`. **Written:** 2026-11-28T16:15Z by the lead.

## Goal

The item parity test `tests/pharma_semantic_databricks/knowledge_parity/test_item_parity.py` merged at b2 7819a91 with 25 open gap pairs in `item_parity.yaml`. Two of them are one-sided gaps on arm N, items that reach arm D but not arm N:

- `semantic_models:*` on `neo4j`. The load writes each `SemanticModel` node with its `instructions`, but no arm N tool output gives that text.
- `table_status:pharma_demo.sandbox.*` on `neo4j`. The sandbox tables' status rows and reasons do not reach an arm N tool output.

Make arm N's tools give both, and remove those two pairs from `open_gaps`. The operator's ruling stamped 15:35Z sets the B-8 rule for C-8: no one-sided gap is left.

Read these first:

- `docs/b2/design.md` lines 63 to 91, the knowledge table and the parity rules.
- `docs/b2/briefs/l-knowledge-parity.md`, with rulings 1 and 2, for how the test reads arm N's outputs.
- `src/pharma_semantic/neo4j/tools.py` (`get_context`), `tool_context.py`, `tool_policy.py` and `semantic.py` (the load plan).

## Acceptance rules

1. **Semantic models reach arm N:** For every semantic model, its name and its `instructions` appear in an arm N tool output, as the item test reads it. The `semantic_models:*` / `neo4j` pair is gone from `open_gaps`, and the item test passes.
2. **Sandbox status reaches arm N:** For every `table_status` row of a `pharma_demo.sandbox.*` table, the table name and its status appear in an arm N tool output. The sandbox rows hold no `reason`, so the item test checks the name and the status only. The `table_status:pharma_demo.sandbox.*` / `neo4j` pair is gone from `open_gaps`, and the item test passes.
3. **Real tool:** The text reaches arm N through the real `get_context` path from graph rows, or through the load output that the item test already reads as arm N's reach. No test-only copy of a query counts, as ruling 1 of `l-knowledge-parity` says. Extend the existing `get_context` tests in `tests/pharma_semantic_neo4j/` with one table-driven case per rule, for the tool's behavior on a fake graph.

## Paths

```paths
semantic/neo4j/tools.cypher
contracts/tools.md
tests/pharma_semantic_neo4j/
tests/pharma_semantic_databricks/knowledge_parity/item_parity.yaml
tests/pharma_semantic_databricks/conftest.py
tests/pharma_eval/test_supply_demo_fence.py
```

**Layer pin, 16:36:04Z:** `tests/pharma_eval/test_supply_demo_fence.py` pins the hash of the arm N Cypher files as `ARM_N_LAYER`. A B-8 change to `tools.cypher` moves it on purpose, so the file joins the fence for that one constant only. The file is not in the approval record.

**Fence ruling, 2026-11-28T16:19Z:** The builder found that every arm N read lives in `semantic/neo4j/tools.cypher`, and that the item test's `PlanGraph` fake in `tests/pharma_semantic_databricks/conftest.py` models each read by hand. So both join the fence, plus `contracts/tools.md` if a nested result field is documented there. `x-dbx-build-output` owns that `conftest.py` until it merges. Change it only after the lead sends `merge b2` to say that branch merged.

**Line budget:** Do not raise the semantic source count. Pay for each new `src/` line inside `src/pharma_semantic/neo4j/`, by removing code that nothing calls or that repeats other code. Name each removal in your report. If you cannot pay in full, stop before you push and report the number. New test lines are allowed: under the operator's ruling stamped 15:55Z, test-line payback waits until B2.b ends.

## Docs to update

None. The lead checks the design's knowledge table at the B-8 end.

## Checks

- `uv run python scripts/b2/fast_checks.py < /dev/null`. It must end with `CLEAN`. Exit 3 means no slot came free, so run it again.
- `timeout 900 uv run pytest tests/pharma_semantic_databricks/knowledge_parity tests/pharma_semantic_neo4j < /dev/null`.
- Push `wp/l-gaps-arm-n` and run `uv run python scripts/b2/ci_wait.py wp/l-gaps-arm-n <full sha> --worktree <your full worktree path> < /dev/null` in the background. It must exit 0.
- Docker is not needed. Use the existing offline fakes.

size estimate: 150 changed lines

## Rulings already made

- **No knowledge change:** Do not change the knowledge YAML under `semantic/shared/knowledge/`, the arm D compile code or the arm D tools.
- **Other pairs stay:** Remove only the two pairs above. The other 23 pairs belong to `l-gaps-arm-d` and `l-gaps-both`.
- **`not_expressible.yaml` stays `[]`:** Both gaps are ones a layer fix closes.
- **No strategy text:** The tool returns the knowledge text as it is. Add no hint about how an agent should use it, because one prompt shape and no strategy hints is a design rule.
- **Offline:** Add no live call, recorded or not.
- **Result shapes, 16:19Z:** Add no new top-level `get_context` key.
  - **Semantic models:** Each metric row in `context_concepts` gains its model's name and `instructions`, read from the `SemanticModel` node that the `Metric` node's `model` names.
  - **Sandbox tables:** The policy rule that bars a status from reported numbers (POL-GOV-04) returns the tables that hold that status, through the existing policy read in `get_context` or `check_policy`. Use whichever path needs fewer lines.
- **Ratio, 16:25:57Z:** The pinned test ratio check runs once a branch adds one source line, so this branch adds none. The sandbox status goes on each table's `context_tables` row as its `status`, which `get_context` passes through whole, in place of the POL-GOV-04 path above. All `src/` changes are reverted, and at 16:27:03Z `src/pharma_semantic/neo4j/` left this fence, so `x-live-aura` can own two files in it.
- **Rule 2 cut, 16:29:46Z:** The 16:25:57Z ruling had a wrong premise. `context_tables` already carries `status`, but the 9 sandbox tables never become rows, because no concept or data product names them. Returning every barred table would lengthen every arm N context, so it is not done. This branch closes rule 1 only. The `table_status:pharma_demo.sandbox.*` / `neo4j` pair stays in `open_gaps`, and the rule 2 case in `tests/pharma_semantic_neo4j/tools/test_context.py` is removed. The lead briefs the sandbox gap as its own branch later, so it is closed before C-8.
- **Line budget, 16:19Z:** Try to pay for new `src/` and Cypher lines inside your fence. If the fast check still fails the semantic source budget, stop before you push and report the number. Do not cut a rule to fit.

## Key requirements

### Keep the plan current

- Only the lead edits the plan. It holds the status of every phase.
- The lead updates the plan when a phase starts, when a checklist item is done, when a track stops and when a phase ends. Each update carries the time from `date -u`.
- Adding or removing work changes the scope. The lead decides it and logs the call on the board. A builder reports such a need to the lead in its report.
- The lead does not start the next phase until the plan shows the current one Complete or Blocked.

### Keep the implementation simple and in scope

- The proposal's section 6 list and section 9 steps are the whole scope. An idea outside them goes in your report as a follow-up, and the lead puts it under "Later" in the audit log.
- Write the least code that meets the acceptance rules above. A maintained library or stock tool beats hand-written code.
- Each acceptance rule gets one test. Edge cases of one rule go in one table-driven test.
- Add no option, flag, setting, abstraction or process that the plan does not name.

## No stalls

- End every script or long command with `< /dev/null`. A stray prompt then gets end of input and exits.
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 900 uv run pytest tests/pharma_semantic_neo4j < /dev/null`. Exit code 124 means the run timed out. Report it.
- The full suite runs only in CI. Run only the test files you change locally.
- `ci_wait.py` has its own deadline. Run it in the background with no `timeout`.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Do not end your turn while a fast check or `ci_wait.py` you started is still running. Wait for its notice, then send the final report.
