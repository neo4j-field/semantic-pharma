# Brief: l-gaps-sandbox

**Track:** L, B-8 part 4, the last one-sided gap. **Branch:** `wp/l-gaps-sandbox`. **Written:** 2026-11-28T17:17Z by the lead.

## Goal

The item parity test `tests/pharma_semantic_databricks/knowledge_parity/test_item_parity.py` keeps one one-sided gap after `l-gaps-arm-d`: the `table_status:pharma_demo.sandbox.*` / `neo4j` pair in `item_parity.yaml`. The 9 sandbox tables in `semantic/shared/knowledge/table_status.yaml` reach arm D but no arm N tool output. They never become `context_tables` rows, because no concept or data product names them. So `context_policies` in `src/pharma_semantic/neo4j/tool_context.py` never lists POL-GOV-04 for them, because it lists a policy only when the policy restricts a context table or names nothing at all.

Make arm N's `get_context` give each sandbox table and its status, and remove that pair from `open_gaps`. The operator's ruling stamped 15:35Z sets the B-8 rule for C-8: no one-sided gap is left. After this branch, only the two-sided pairs stay open.

Read these first:

- `docs/b2/design.md` lines 63 to 91, the knowledge table and the parity rules.
- `docs/b2/briefs/l-knowledge-parity.md`, with rulings 1 and 2, for how the test reads arm N's outputs. Arm N's reach is the `n_hay` fixture: the `get_context` results for each concept name and for no concept, plus the ReferenceSet and ReferenceRow rows of the load plan.
- `docs/b2/briefs/l-gaps-arm-n.md`, mainly the rulings at 16:25:57Z and 16:29:46Z, for why the earlier branch did not close this pair.
- `semantic/neo4j/tools.cypher`, the `policy_rules` read.
- `src/pharma_semantic/neo4j/tool_context.py`, `context_policies`.
- `contracts/tools.md` line 148, the `policies` field of `get_context`.

## Acceptance rules

1. **Sandbox status reaches arm N:** For every `table_status` row of a `pharma_demo.sandbox.*` table, the table name and its status appear in an arm N `get_context` output, as the item test reads it. The `table_status:pharma_demo.sandbox.*` / `neo4j` pair is gone from `open_gaps`, and the item test passes.
2. **Status-scoped policies are always listed:** A policy that restricts by table status, such as POL-GOV-04, is in every `get_context` result's `policies`, even when no context table holds one of its statuses and when the question matches no concept. Its entry gains `status_tables`, a list of `{table, status}` for every table whose status the policy names, ordered by table. Its `tables` and `columns` still name only the context tables it restricts. A policy scoped only by table or column is listed as before. Extend the existing `context_policies` or `get_context` test in `tests/pharma_semantic_neo4j/` with one table-driven test for this rule, on a fake graph: a status-scoped policy with and without a matching context table, a table-scoped policy with none, and an unscoped policy.
3. **Real tool:** The text reaches arm N through the real `policy_rules` read and `context_policies`. No test-only copy of a query counts, as ruling 1 of `l-knowledge-parity` says. Update the item test's `PlanGraph` fake in `tests/pharma_semantic_databricks/conftest.py` so it models the changed `policy_rules` read from the load plan, the way it models the other reads.

## Paths

```paths
semantic/neo4j/tools.cypher
src/pharma_semantic/neo4j/tool_context.py
contracts/tools.md
tests/pharma_semantic_neo4j/
tests/pharma_semantic_databricks/knowledge_parity/item_parity.yaml
tests/pharma_semantic_databricks/conftest.py
tests/pharma_semantic_databricks/knowledge_parity/test_genie_knowledge.py
tests/pharma_eval/test_supply_demo_fence.py
```

**Genie knowledge test:** `test_genie_knowledge.py` line 54 asserts that a no-concept `get_context` lists only the unscoped policies. Rule 2 adds POL-GOV-04 there. Change only that assertion, so it also expects the policies with a table status.

**Layer pin:** `tests/pharma_eval/test_supply_demo_fence.py` pins the hash of the arm N Cypher files as `ARM_N_LAYER`. The `tools.cypher` change moves it on purpose. Update that one constant and name it in your report. Change nothing else in that file.

**Line budget:** Do not raise the semantic source count. Pay for each new `src/` line inside `src/pharma_semantic/neo4j/`, by removing code that nothing calls or that repeats other code. Name each removal in your report. The pinned 1.2 test ratio applies once the branch adds a source line, so keep the tests lean. Test-line payback waits until B2.b ends, under the operator's ruling stamped 15:55Z. If the fast check still fails a budget, stop before you push and report the number. Do not cut a rule to fit.

## Docs to update

- `contracts/tools.md` line 148: add `status_tables` to the `policies` field list, and say that a policy scoped by table status is always listed with the tables that hold its statuses. Load the `no-emdash` skill first.

## Checks

- `uv run python scripts/b2/fast_checks.py < /dev/null`. It must end with `CLEAN`. Exit 3 means no slot came free, so run it again.
- `timeout 900 uv run pytest tests/pharma_semantic_databricks/knowledge_parity tests/pharma_semantic_neo4j tests/pharma_eval/test_supply_demo_fence.py < /dev/null`.
- Push `wp/l-gaps-sandbox` and run `uv run python scripts/b2/ci_wait.py wp/l-gaps-sandbox <full sha> --worktree <your full worktree path> < /dev/null` in the background. It must exit 0.
- Docker is not needed. Use the existing offline fakes.

size estimate: 120 changed lines

## Rulings already made

- **Split, at 17:33:23Z:** The first build failed the pinned test ratio, at 36 test lines for 7 source lines. The ratio is pinned, so it is not waived, and the work is split by path into three branches that merge in order. First, `wp/l-gaps-sandbox-fakes` adds `status_tables` to the two test fakes. Second, this branch carries the source, Cypher and contract change, `CONTEXT_POLICY_KEYS`, the no-match test fix, the genie knowledge assertion, the layer pin and the `item_parity.yaml` pair. Third, `wp/l-gaps-sandbox-test` adds the rule 2 table-driven test. This branch must add at most 8 test lines.
- **Route:** The `policy_rules` read in `tools.cypher` returns `status_tables` for each policy: the `fqName` and `status` of each `Table` whose `status` is in the policy's `tableStatus`, ordered by `fqName`. `context_policies` keeps a policy when it restricts a context table, names nothing, or names a table status, and passes `status_tables` through. A policy with no table status gets an empty `status_tables`. This lists POL-GOV-04 in every result, with the deprecated and sandbox tables, about 13 names. That is short, and it is the policy's own knowledge, so it is the route. The 16:29:46Z cut in `l-gaps-arm-n` was about adding every barred table as a `context_tables` row, which this does not do.
- **No new top-level key:** `get_context` keeps its keys. The new field sits inside each `policies` entry.
- **No knowledge change:** Do not change the knowledge YAML under `semantic/shared/knowledge/`, the load plan in `semantic.py`, the arm D compile code or the arm D tools.
- **Other pairs stay:** Remove only the one pair above. The two-sided pairs stay.
- **`not_expressible.yaml` stays `[]`:** A layer fix closes this gap.
- **No strategy text:** The tool returns the knowledge text as it is. Add no hint about how an agent should use it, because one prompt shape and no strategy hints is a design rule.
- **Offline:** Add no live call, recorded or not. The next Aura reset loads the changed Cypher.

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
