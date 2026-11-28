# Brief: l-gaps-both-n

**Track:** L, B-8 part 5, the arm N half of `l-gaps-both`. **Branch:** `wp/l-gaps-both-n`. **Written:** 2026-11-28T18:31:30Z by the lead.

## Goal

The item parity test `tests/pharma_semantic_databricks/knowledge_parity/test_item_parity.py` keeps 20 two-sided gap pairs in `item_parity.yaml`. This branch closes two of them on arm N:

- `join_paths:*` on `neo4j`. The load plan writes each join path as a `JoinPath` node with `FROM_CONCEPT` and `TO_CONCEPT` edges, in `_join_paths` in `src/pharma_semantic/neo4j/semantic.py`. No `get_context` read returns them. The design's knowledge table in `docs/b2/design.md` line 72 gives join paths to arm N through `get_context`.
- `concept_relationships:*` on `neo4j`. The load plan writes each `domain.yaml` relationship as a typed edge between two `Concept` nodes, through `concept_rel`. No `get_context` read returns them either.

Make arm N's `get_context` give both, and remove those two pairs from `open_gaps`. The arm D half of the same two kinds is the next branch, `l-gaps-both-d`, which starts after this one merges, because both edit `item_parity.yaml`.

Read these first:

- `docs/b2/design.md` lines 63 to 91, the knowledge table and the parity rules.
- `docs/b2/briefs/l-knowledge-parity.md`, with rulings 1 and 2, for how the test reads arm N's outputs. Arm N's reach is the `n_hay` fixture: the `get_context` results for each concept name and for no concept, plus the ReferenceSet and ReferenceRow rows of the load plan.
- `docs/b2/briefs/l-gaps-sandbox.md` and its ruling on the `PlanGraph` fake, the most recent change to a `get_context` read.
- The `lost` fixture in the item test. A relationship must appear with its source, type and target on one output line. Every other item needs its key and its main text anywhere in the output.
- `semantic/neo4j/tools.cypher`, the concepts read that `get_context` uses.
- `src/pharma_semantic/neo4j/tool_context.py`, where the concept entries are built.
- `contracts/tools.md` line 145, the `concepts` field of `get_context`.

## Acceptance rules

1. **Join paths reach arm N:** Each entry in `get_context`'s `concepts` gains `join_paths`. It is a list of `{name, description, transform, steps, platforms, max_depth}` for each join path whose from or to concept is that concept, ordered by name. It is empty when the concept has none. For every join path, its name and its `description` appear in an arm N output, as the item test reads it. The `join_paths:*` / `neo4j` pair is gone from `open_gaps`, and the item test passes.
2. **Relationships reach arm N:** Each concept entry gains `relationships`. It is a list of strings `"<source> <TYPE> <target>"` for each `domain.yaml` relationship that has the concept as its source or its target, sorted. The source and target are the concept names `domain.yaml` uses, such as `"Prescription WRITTEN_BY Prescriber"`. It is empty when the concept has none. The `concept_relationships:*` / `neo4j` pair is gone from `open_gaps`, and the item test passes.
3. **Real tool:** The text reaches arm N through the real `tools.cypher` read and `tool_context.py`. No test-only copy of a query counts, as ruling 1 of `l-knowledge-parity` says. Update the `PlanGraph` fake in `tests/pharma_semantic_databricks/conftest.py` so it models the changed read from the load plan, the way it models the other reads. Extend the existing `get_context` concept test in `tests/pharma_semantic_neo4j/` with one table-driven test for rules 1 and 2, on a fake graph. Its cases are a concept that is the from end of a join path, one that is the to end, one with neither, a concept that is a relationship's source, one that is its target, and one with no relationship.

## Paths

```paths
semantic/neo4j/tools.cypher
semantic/neo4j/README.md
src/pharma_semantic/neo4j/tool_context.py
src/pharma_semantic/neo4j/tools.py
contracts/tools.md
tests/pharma_semantic_neo4j/tools/
tests/pharma_semantic_databricks/knowledge_parity/item_parity.yaml
tests/pharma_semantic_databricks/conftest.py
tests/pharma_semantic_databricks/knowledge_parity/test_genie_knowledge.py
tests/pharma_eval/test_supply_demo_fence.py
```

**Source files:** Change `tool_context.py` for the rules. Change any other file under `src/pharma_semantic/neo4j/` only to remove code that nothing calls or that repeats other code, to pay for new lines. Do not change the load plan, `semantic.py` or `model.py` beyond such removals.

**Genie knowledge test:** If an assertion in `test_genie_knowledge.py` pins the exact keys of a `get_context` concept entry, change only that assertion so it expects the two new keys.

**Layer pin:** `tests/pharma_eval/test_supply_demo_fence.py` pins the hash of the arm N Cypher files as `ARM_N_LAYER`. The `tools.cypher` change moves it on purpose. Update that one constant and name it in your report. Change nothing else in that file.

**Line budget:** Do not raise the semantic source count. Pay for each new `src/` line inside `src/pharma_semantic/neo4j/`, by removing code that nothing calls or that repeats other code. Name each removal in your report. The pinned 1.2 test ratio applies once the branch adds a source line, so keep the tests lean. Test-line payback waits until B2.b ends, under the operator's ruling stamped 15:55Z. If the fast check still fails a budget or the ratio, stop before you push and report the numbers. The lead then splits the branch by path, as it did for `l-gaps-sandbox`. Do not cut a rule to fit.

## Docs to update

- `contracts/tools.md` line 145: add `join_paths` and `relationships` to the `concepts` field, with their fields and order as rules 1 and 2 give them. Load the `no-emdash` skill first.

## Checks

- `uv run python scripts/b2/fast_checks.py < /dev/null`. It must end with `CLEAN`. Exit 3 means no slot came free, so run it again.
- `timeout 900 uv run pytest tests/pharma_semantic_databricks/knowledge_parity tests/pharma_semantic_neo4j tests/pharma_eval/test_supply_demo_fence.py < /dev/null`.
- Push `wp/l-gaps-both-n` and run `uv run python scripts/b2/ci_wait.py wp/l-gaps-both-n <full sha> --worktree <your full worktree path> < /dev/null` in the background. It must exit 0.
- Docker is not needed. Use the existing offline fakes.

size estimate: 120 changed lines

## Rulings already made

- **Paths narrowed, at 18:49:23Z:** The paths block now names only the files the first build changed. `graph.py`, `config.py` and `tests/pharma_semantic_neo4j/test_graph.py` go to `wp/x-aura-certifi`. The source-files note below still holds for `tool_context.py` and `tools.py`.

- **Split, at 18:42:55Z:** The first build at 20a0697 failed only the pinned test ratio, at 77 test lines for 14 source lines. The ratio is pinned, so it is not waived, and the work splits by path into two branches that merge in order.
  - **This branch:** It keeps `tools.cypher`, `tool_context.py`, `tools.py`, `contracts/tools.md`, the `ARM_N_LAYER` pin and the 6 `"relationships": []` lines the existing `FakeGraph` rows in `test_context.py` need. It also fixes `semantic/neo4j/README.md` line 15 so it lists the two new fields.
  - **What this branch leaves out:** The branch drops the `PlanGraph` fake change, the `item_parity.yaml` removal and the new table-driven test. Restore those files to the merge base in a new commit. Do not rewrite or force push.
  - **Pairs stay open for now:** The two `neo4j` pairs stay in `open_gaps` here. The unchanged `PlanGraph` fake still gives arm N no join path or relationship, so each pair still matches a missing item.
  - **What the second branch carries:** `wp/l-gaps-both-n-test` carries the dropped parts, as `docs/b2/briefs/l-gaps-both-n-test.md` gives them. It adds no source line.
  - **Gate for this branch:** The fast check must be CLEAN, including the ratio.
- **Route, at 18:31:30Z:** The two kinds go inside each `concepts` entry, because a join path and a relationship each belong to the concepts at their ends. `get_context` keeps its top-level keys. The read follows the edges the load plan already writes. It adds no node, edge or property.
- **One line per relationship:** A relationship is one string, so its three parts sit on one output line, as the item test requires. Do not change the item test.
- **No knowledge change:** Do not change the knowledge YAML under `semantic/shared/knowledge/`, the load plan, the arm D compile code or the arm D tools.
- **Other pairs stay:** Remove only the two `neo4j` pairs above. The `databricks` pairs for the same kinds stay for `l-gaps-both-d`. The `platforms`, `roles`, `standards`, `teams` and `warehouse_metadata` pairs stay.
- **`not_expressible.yaml` stays `[]`:** A layer fix closes both gaps.
- **No strategy text:** The tool returns the knowledge text as it is. Add no hint about how an agent should use a join path, because one prompt shape and no strategy hints is a design rule.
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
