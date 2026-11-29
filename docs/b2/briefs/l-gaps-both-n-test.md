# Brief: l-gaps-both-n-test

**Track:** L, B-8 part 5, the second of two branches. **Branch:** `wp/l-gaps-both-n-test`. **Written:** 2026-11-28T18:42:55Z by the lead.

## Goal

`wp/l-gaps-both-n` gives arm N's `get_context` concept entries `join_paths` and `relationships`, as its brief `docs/b2/briefs/l-gaps-both-n.md` says. The pinned test ratio split that work by path. This branch carries the test half: the `PlanGraph` fake, the two `open_gaps` pairs and the table-driven test. It starts only after `wp/l-gaps-both-n` merges, from the `b2` tip that holds it.

Read `docs/b2/briefs/l-gaps-both-n.md` first, mainly its acceptance rules 1 to 3 and its split ruling. The first build at commit 20a0697 already wrote these parts. Use `git show 20a0697:<path>` to read them, and carry them over by hand onto the new tip.

## Acceptance rules

1. **Join paths close on arm N:** The `PlanGraph` fake in `tests/pharma_semantic_databricks/conftest.py` returns `join_paths` from the load plan for the changed concepts read. The `join_paths:*` / `neo4j` pair is gone from `open_gaps`, and the item test passes.
2. **Relationships close on arm N:** The same fake returns `relationships` from the load plan. The `concept_relationships:*` / `neo4j` pair is gone from `open_gaps`, and the item test passes.
3. **One table-driven test:** `tests/pharma_semantic_neo4j/tools/test_context.py` gains one table-driven test for rules 1 and 2 of `l-gaps-both-n`, on a fake graph. Its cases are a concept that is the from end of a join path, one that is the to end, one with neither, a concept that is a relationship's source, one that is its target, and one with no relationship.

## Paths

```paths
tests/pharma_semantic_databricks/conftest.py
tests/pharma_semantic_databricks/knowledge_parity/item_parity.yaml
tests/pharma_semantic_neo4j/tools/test_context.py
```

**Line budget:** The branch adds no source line, so the ratio does not apply. Test-line payback waits until B2.b ends, under the operator's ruling stamped 15:55Z. Keep the tests lean anyway.

## Docs to update

None.

## Checks

- `uv run python scripts/b2/fast_checks.py < /dev/null`. It must end with `CLEAN`. Exit 3 means no slot came free, so run it again.
- `timeout 900 uv run pytest tests/pharma_semantic_databricks/knowledge_parity tests/pharma_semantic_neo4j < /dev/null`.
- Push `wp/l-gaps-both-n-test` and run `uv run python scripts/b2/ci_wait.py wp/l-gaps-both-n-test <full sha> --worktree <your full worktree path> < /dev/null` in the background. It must exit 0.
- Docker is not needed.

size estimate: 80 changed lines

## Rulings already made

- **Split, at 18:42:55Z:** See the split ruling in `docs/b2/briefs/l-gaps-both-n.md`. This branch changes no file outside its paths.
- **PlanGraph placeholder, at 18:54:19Z:** The merged source half left one `"relationships": []` line in the `PlanGraph` fake, because `concept_entry` needs the key. Replace that line with the real rows. Do not add a second key.
- **Other pairs stay:** Remove only the two `neo4j` pairs. The `databricks` pairs for the same kinds stay for `l-gaps-both-d`. The `platforms`, `roles`, `standards`, `teams` and `warehouse_metadata` pairs stay.
- **No change to the item test:** `test_item_parity.py` stays as it is.
- **Offline:** Add no live call, recorded or not.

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
