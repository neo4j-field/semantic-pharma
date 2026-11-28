# Brief: l-knowledge-parity

**Track:** L, B-8 part 1, item-level knowledge parity. **Branch:** `wp/l-knowledge-parity`. **Written:** 2026-11-28T08:43:01Z by the lead.

## Goal

One offline test proves, item by item, that every knowledge item reaches both layer arms. For each item it shows that arm D's tools can reach it and that arm N's tools can reach it. An item one platform cannot express sits in `semantic/shared/parity/not_expressible.yaml` instead. A missing item that is not on that list fails the test. The test needs no live call.

Read these first. They are the spec:

- `docs/plans/fix-benchmarking.md` line 136 (knowledge parity) and `docs/b2/design.md` lines 63 to 91 (the knowledge table and the parity rules).
- `src/pharma_semantic/shared/knowledge_schema.py` (`KnowledgeBase`, line 329) and `src/pharma_semantic/shared/knowledge.py` (`load_knowledge`).
- `tests/pharma_semantic_databricks/knowledge_parity/conftest.py`, `test_catalog_metadata.py` and `test_genie_knowledge.py`. They already compare policies, concepts, rules, metrics and table docs between the arms, and they build the offline arm D outputs and arm N's `get_context` results.

## Acceptance rules

1. **Every item:** The test has one case per knowledge item, over every list field of `KnowledgeBase` and every metric from `KnowledgeBase.metrics()`. An item's id is `<field>:<key>`, where the key is the item's `id`, its `name` or its `table`, whichever it has. The case list comes from the loaded `KnowledgeBase`, not from a hand-written list, so a new item gets a case by itself.
2. **Both arms reach it:** For each item, the item's key and its main text field appear in an arm D tool output and in an arm N tool output. Arm D's outputs are the compiled Genie space text, the UC table and column docs, the metric views, the certified functions and the `get_reference` sets. Arm N's outputs are the `get_context` results and its `get_reference` sets. The main text field of each kind is one row of data in the test.
3. **The committed list:** `semantic/shared/parity/not_expressible.yaml` lists entries with `item`, `platform` (`databricks` or `neo4j`) and a one-line `reason`. A Pydantic model in the test validates it. An item that is missing on a platform passes only when that pair is listed. A listed pair whose item does reach that platform fails, so the list cannot go stale. An entry whose item id does not exist fails too. Rules 2 and 3 share one table-driven test.

## Paths

```paths
tests/pharma_semantic_databricks/
tests/pharma_semantic_neo4j/
tests/pharma_semantic_shared/
semantic/shared/parity/not_expressible.yaml
```

**Line budget:** Do not raise the source count of any package. This branch adds no `src/` line. The new test must not raise the line count of its test package. Pay for it by deleting the cases in `test_catalog_metadata.py` and `test_genie_knowledge.py` that the item test now covers: a check that one arm holds the key and text of an item the item test checks. Keep a test that checks something the item test does not, such as exact field equality between the arms, tag rules or the absence of implementation notes. Name each deleted test and what still covers it in your report. If you cannot pay in full, stop and report before you push.

## Docs to update

None. The design's knowledge table is checked by the lead at the B-8 end.

## Checks

- `uv run python scripts/b2/fast_checks.py < /dev/null`. It must end with `CLEAN`. Exit 3 means no slot came free, so run it again.
- `timeout 900 uv run pytest tests/pharma_semantic_databricks/knowledge_parity < /dev/null`.
- Push `wp/l-knowledge-parity` and run `uv run python scripts/b2/ci_wait.py wp/l-knowledge-parity <full sha> --worktree <your full worktree path> < /dev/null` in the background. It must exit 0.

size estimate: 300 changed lines

## Rulings already made

- **No layer change:** Do not change the knowledge YAML, the compile code or the tools. If an item reaches neither arm, or reaches one arm only for a reason that a code fix would remove, stop and report the item ids. The lead rules whether it goes on the list or needs a fix branch.
- **Real gaps only:** Put a pair on `not_expressible.yaml` only when the platform has no place for that kind of knowledge. Give the reason in one line. Name every entry in your report.
- **Offline:** Use the existing offline fixtures. Add no live call, recorded or not.
- **Later B-8 parts:** The shared prompt template, the base tool parity test, the certified query parity test and the exposure table check are later B-8 branches. Do not start them here.
- **Report:** The report's D against N section reads `not_expressible.yaml` in a later Track R branch. Do not add a loader under `src/`.

## Ruling 1, 2026-11-28T08:54:34Z

The builder stopped at 2b9b84e. 113 items reach at most one arm, and the test raised the semantic test count by 177. Every gap it found is one a layer fix would close, so none goes on `not_expressible.yaml`.

- **Open gaps:** The test holds one committed tuple `OPEN_GAPS` of `(pattern, platform)` pairs. A pattern is an item id or an `fnmatch` pattern such as `concepts:*`. An item that misses a platform passes when its pair matches `OPEN_GAPS` or `not_expressible.yaml`. An `OPEN_GAPS` pair that matches no missing item fails, the same rule as the list, so each fix branch must remove its pairs. Group the pairs by kind to save lines: one pair per field and platform, and item ids only where a kind fails in part, such as the four `warehouse_metadata` tables and the `table_status:pharma_demo.sandbox.*` tables. B-8 stays open until `OPEN_GAPS` is empty. Later Track L branches fix the layers.
- **`not_expressible.yaml`:** It stays `[]`, as you have it.
- **Relationships:** A relationship's id is `concept_relationships:<source> <type> <target>`. It reaches an arm when one output line holds its source, its type and its target. That replaces the one-word type check.
- **Field choices:** Your main text fields stand.
- **Arm N `get_reference`:** Drop the `ReferenceGraph` subclass. A test copy of the Cypher queries proves nothing about the real tool. Arm N's reference reach is the reference rows and set text in the neo4j layer's compiled load output, the same way the arm D side reads compiled outputs. If that output holds no set text, the `imported_sets` pairs go in `OPEN_GAPS`.
- **Line budget:** You may pay anywhere in `tests/pharma_semantic_databricks/`, `tests/pharma_semantic_neo4j/` and `tests/pharma_semantic_shared/`. Delete only a test or row whose check another test already makes, and name each one and what still covers it in your report. Do not delete from `live_deploy/`, `test_integration_docker.py`, either `test_arm_neutral_text.py` or the certified query tests, because B-8 and C-3 rely on them. Fold cases into the new table-driven test where one fits. The semantic test count must not rise. If you cannot pay in full, stop and report before you push.

## Ruling 2, 2026-11-28T09:02:19Z

The builder stopped at 248ac2c, still 142 semantic test lines over, with no more fully covered tests to delete. The budgets count Python lines only.

- **Data file:** Move `OPEN_GAPS` and the main text field table out of Python into `tests/pharma_semantic_databricks/knowledge_parity/item_parity.yaml`, with the Pydantic models in the test reading them. Keep one key per line in the YAML. Every rule from ruling 1 still applies to the pairs.
- **No partial-cover deletions:** Do not delete a test whose check nothing else makes.
- **Then stop:** Run the fast check and report the semantic test count. If it still rises, stop before you push and report the number. The lead takes the rest to the operator.

## Key requirements

### Keep the plan current

- Only the lead edits the plan. It holds the status of every phase.
- The lead updates the plan when a phase starts, when a checklist item is done, when a track stops and when a phase ends. Each update carries the time from `date -u`.
- Adding or removing work changes the scope, so it goes to `docs/b2/blocked.md`, not into the plan. A builder reports such a need to the lead in its report.
- The lead does not start the next phase until the plan shows the current one Complete or Blocked.

### Keep the implementation simple and in scope

- The proposal's section 6 list and section 9 steps are the whole scope. An idea outside them goes in your report as a follow-up, and the lead puts it under "Later" in the audit log.
- Write the least code that meets the acceptance rules above. A maintained library or stock tool beats hand-written code.
- Each acceptance rule gets one test. Edge cases of one rule go in one table-driven test.
- Add no option, flag, setting, abstraction or process that the plan does not name.

## No stalls

- End every script or long command with `< /dev/null`. A stray prompt then gets end of input and exits.
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 900 uv run pytest tests/pharma_semantic_databricks/knowledge_parity < /dev/null`. Exit code 124 means the run timed out. Report it.
- The full suite runs only in CI. Run only the test files you change locally.
- `ci_wait.py` has its own deadline. Run it in the background with no `timeout`.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Do not end your turn while a fast check or `ci_wait.py` you started is still running. Wait for its notice, then send the final report.
