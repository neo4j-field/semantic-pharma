# Brief: l-gaps-both-d

**Track:** L, B-8 part 5, the arm D half of `l-gaps-both`. **Branch:** `wp/l-gaps-both-d`. **Written:** 2026-11-28T19:10:00Z by the lead.

## Goal

`l-gaps-both-n` and `l-gaps-both-n-test` closed the `join_paths:*` and `concept_relationships:*` pairs on `neo4j`. The same two pairs stay open on `databricks` in `tests/pharma_semantic_databricks/knowledge_parity/item_parity.yaml`, so both kinds are now one-sided gaps. C-8 needs no one-sided gap left. This branch closes both on arm D.

The design's knowledge table in `docs/b2/design.md` line 72 gives join paths to arm D through Genie. Arm D's reach in the item test is the `d_hay` fixture in `test_item_parity.py`: the Genie space leaves, the UC table docs, the metric views, the functions and the reference sets. The knowledge pages are not in it, because no arm D tool reads them. Today a Genie join spec comment names only its join path, and no arm D output holds a join path's description or a concept relationship.

Read these first:

- `docs/b2/design.md` lines 63 to 91, the knowledge table and the parity rules.
- `docs/b2/briefs/l-gaps-both-n.md`, the arm N half, and its rulings.
- `text_instruction` in `src/pharma_semantic/databricks/genie_instructions.py`, which builds the Genie text instruction by section.
- `src/pharma_semantic/databricks/pages.py` lines 219 to 228, which already render both kinds for the knowledge pages.
- The `lost` fixture in `test_item_parity.py`. A relationship must appear with its source, type and target on one output line.

## Acceptance rules

1. **Join paths reach arm D:** The Genie text instruction gains a `Join paths` section with one line per join path in `kb.join_paths`, `- <name>: <description>`, ordered by name. The `join_paths:*` / `databricks` pair is gone from `open_gaps`, and the item test passes.
2. **Relationships reach arm D:** The text instruction gains a `Concept relationships` section with one line per `kb.concept_relationships` entry, `- <source> <TYPE> <target>.`, sorted. The `concept_relationships:*` / `databricks` pair is gone from `open_gaps`, and the item test passes.
3. **Real output:** The text reaches arm D through the compiled Genie space, as ruling 1 of `l-knowledge-parity` says. The compile still passes its `MAX_TEXT_CHARS` check.

**Tests:** The item test in `test_item_parity.py` proves rules 1 and 2 once the pairs are gone. This branch adds no new test, because a new test would break the pinned 1.2 ratio, as it did for `l-gaps-both-n`. The cross-arm check that each line matches arm N's `get_context` goes in `wp/l-gaps-both-d-test`, which the lead briefs after this merges. If an existing assertion pins the exact text instruction or its section list, in `test_genie_knowledge.py`, `test_compile.py` or `test_genie_check.py`, change only that assertion and name it in your report.

## Paths

```paths
src/pharma_semantic/databricks/
tests/pharma_semantic_databricks/knowledge_parity/item_parity.yaml
tests/pharma_semantic_databricks/knowledge_parity/test_genie_knowledge.py
tests/pharma_semantic_databricks/test_compile.py
tests/pharma_semantic_databricks/test_genie_check.py
semantic/databricks/
tests/pharma_eval/test_supply_demo_fence.py
```

**Committed compile, 19:39:11Z:** The builder found that the new text changes the committed compile output. `test_committed_compile.py` and `test_compile.py` compare against that output. So `semantic/databricks/` and the layer pin join the fence, as in the `l-gaps-arm-d` ruling stamped 17:03:08Z.
- Regenerate the committed output the way its freshness test and `semantic/databricks/README.md` say. Use `pharma-dbx compile` on the fixture manifest and the generator data, end the command with `< /dev/null`, and wrap it in `timeout`.
- The compile only reads `data/`. Write nothing there.
- Commit only the files the compile changes.

**Layer pin:** `tests/pharma_eval/test_supply_demo_fence.py` pins the arm D layer hash as `ARM_D_LAYER`. Your recompile moves it on purpose. Update that one constant from the new committed files and name it in your report. Change nothing else in that file. Add `tests/pharma_eval/test_supply_demo_fence.py` to your pytest run.

**Source files:** Change `genie_instructions.py` for the rules. Change any other file under `src/pharma_semantic/databricks/` only to remove code that nothing calls or that repeats other code, to pay for new lines. Name each removal in your report.

**Line budget:** Do not raise the semantic source count. The pinned 1.2 test ratio applies to the lines you add under `tests/`. If the fast check still fails a budget or the ratio, stop before you push and report the numbers. Do not cut a rule to fit.

## Docs to update

None. `contracts/tools.md` describes `genie_ask` by its input and result, not by the Genie text.

## Checks

- `uv run python scripts/b2/fast_checks.py < /dev/null`. It must end with `CLEAN`. Exit 3 means no slot came free, so run it again.
- `timeout 900 uv run pytest tests/pharma_semantic_databricks < /dev/null`.
- Push `wp/l-gaps-both-d` and run `uv run python scripts/b2/ci_wait.py wp/l-gaps-both-d <full sha> --worktree <your full worktree path> < /dev/null` in the background. It must exit 0.
- Make no live call. The next C-3 deploy carries the new Genie text.

size estimate: 40 changed lines

## Rulings already made

- **Route:** The text instruction, because it is the arm D output that already carries the business rules and the concepts, and one section per kind keeps each relationship on one line. Do not add the pages to `d_hay`, and do not change the item test.
- **Same text as the pages:** Use the same line shapes `pages.py` uses, so both Databricks outputs read the same.
- **No knowledge change:** Do not change the knowledge YAML under `semantic/shared/knowledge/`, the Genie join specs, the arm N code or the arm D tools.
- **Other pairs stay:** Remove only the two `databricks` pairs above. The `platforms`, `roles`, `standards`, `teams` and `warehouse_metadata` pairs stay.
- **No strategy text:** The section gives the knowledge text as it is, with no hint on how to use a join path.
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
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 900 uv run pytest tests/pharma_semantic_databricks < /dev/null`. Exit code 124 means the run timed out. Report it.
- The full suite runs only in CI. Run only the test files you change locally.
- `ci_wait.py` has its own deadline. Run it in the background with no `timeout`.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Do not end your turn while a fast check or `ci_wait.py` you started is still running. Wait for its notice, then send the final report.
