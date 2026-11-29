# Brief: knowledge-gaps

Branch `op/b3-knowledge-gaps`. Track: Phase 3, backlog item 19, the "Pretag gaps" item of `docs/plans/b3-plan.md`. The lead wrote this brief at 2026-11-29T19:41Z. **HELD, 2026-11-29T20:25Z, by olliz's ruling. No builder starts in B3.** It changes both layers, so the compiled layer would no longer match what is deployed until a redeploy, and every redeploy waits for After B3. Untuned D must stay the B2 layer as deployed. Backlog item 19 moves into the tuned layer plan, with its redeploy After B3. For A6, K's text leaves out the `open_gaps` items instead, in `new-arms`. The text below stays as the starting point for that later work.

## Goal

Both layers compile from the shared knowledge in `semantic/shared/knowledge/`. The item parity test, `tests/pharma_semantic_databricks/knowledge_parity/test_item_parity.py`, checks that each knowledge item's key and main text reach both arms' served output. Its `open_gaps` list in `item_parity.yaml` names 16 pairs that neither layer serves yet:

- every `platforms`, `roles`, `standards` and `teams` item, on both platforms;
- the `warehouse_metadata` comments of `core.account`, `core.call_act`, `core.call_plan` and `core.territory`, on both platforms.

This branch makes both compilers serve them, so the B3 batch's D, N and K arms hold the same knowledge.

## Acceptance rules

1. **Databricks serves the gaps:** Each gap item's key and main text reach the arm D output that the test's `d_hay` fixture reads. That output is the Genie space, the UC doc rows, the metric views or the `50_` and `60_` SQL files.
   - **Where:** Use the place that already serves the nearest kind of item. For example, `pages.py` already links standards to concepts.
   - **Genie limits:** Keep within every existing Genie size limit and its test.
2. **Neo4j serves the gaps:** Each gap item's key and main text reach an arm N `get_context` result or the reference rows, which the `n_hay` fixture reads.
   - **Where:** `semantic.py` already makes team, role and standard nodes. Prefer serving the nodes that exist over adding new ones.
3. **The list is empty:** `open_gaps` in `item_parity.yaml` becomes `[]`. The parity test fails on any pair that matches no missing item, so this is the test for rules 1 and 2. Add no new test unless a rule cannot be seen through the parity test.
4. **Same knowledge on both:** No item reaches one platform only. Add no entry to `not_expressible.yaml`. If an item cannot be expressed on one platform, stop and report, because that is a design call.

## Paths

```paths
src/pharma_semantic/databricks/pages.py
src/pharma_semantic/databricks/uc_metadata.py
src/pharma_semantic/databricks/genie_instructions.py
src/pharma_semantic/databricks/compile.py
src/pharma_semantic/neo4j/semantic.py
src/pharma_semantic/neo4j/tool_context.py
src/pharma_semantic/neo4j/tools.py
src/pharma_semantic/neo4j/model.py
src/pharma_semantic/shared/contracts.py
tests/pharma_semantic_databricks/knowledge_parity/item_parity.yaml
```

- **Shared knowledge:** Do not edit any file in `semantic/shared/knowledge/`. The gap is in what the compilers emit, not in the knowledge.
- **A path not listed:** If the fix needs a source file outside this list, stop and report. The lead adds it to the brief.

## Checks

- `timeout 900 uv run pytest tests/pharma_semantic_databricks/knowledge_parity tests/pharma_semantic_databricks/test_compile.py tests/pharma_semantic_databricks/test_committed_compile.py tests/pharma_semantic_databricks/test_arm_neutral_text.py tests/pharma_semantic_neo4j/test_arm_neutral_text.py < /dev/null`.
- **Committed output:** If `test_committed_compile.py` fails because a committed compile file must change, stop and report. That file is outside the paths.
- Run the Neo4j unit tests that cover the files you change, with no Docker. Name them in your report.
- The fast check, `uv run python scripts/b2/fast_checks.py < /dev/null`, must say CLEAN. Exit 3 means no slot came free, so run it again.
- Push `op/b3-knowledge-gaps` with `git push origin op/b3-knowledge-gaps`. Then run `uv run python scripts/b2/ci_wait.py op/b3-knowledge-gaps <full tip SHA> --worktree <your worktree> < /dev/null` in the background.

## Report

- **Where each kind went:** Name, for each of the six kinds, the place it now reaches on each platform.
- **Lines:** Give the `semantic` source and test counts from the fast check.
- **Snapshot:** Say whether the Databricks `snapshot.json` id changes. It is expected to, because the layer content changes.

## Budget

size estimate: 130 changed lines.

| Part | Estimate | With the 25% margin |
|---|---|---|
| `semantic` source: Databricks +45, Neo4j +40, the four table comments +5 | +90 | +115 |
| `semantic` tests, warn-only: the 16 `open_gaps` lines are YAML, so they are not counted | 0 | 0 |

- **Budget:** The `semantic` source budget has no headroom after `uc-context`. `eval-budget-3` raises it for this branch only, on olliz's go. Source must not pass the number it sets.
- **Size stop line:** Stop and report if the diff passes 250 changed lines.

## Rulings already made

- **One branch:** The six kinds go in one branch, because both platforms share `item_parity.yaml`.
- **Order:** This branch comes after `new-arms`, by toq's work order: harness briefs first, then backlog fixes. K's knowledge text is the whole knowledge, so the layers must serve all of it before the scored batch. The pre-registration names K's hash only at the freeze.
- **No live change:** The layers are compiled offline. There is no deploy and no redeploy. The redeploy waits for "After B3".
- **No new dependency:** If one seems needed, stop. That is a hard limit.
- **Merging b3:** Do not `git merge b3` unless the lead asks. If it does, its message names the `ci_wait.py` option to use. `git fetch` is denied, so a merge always uses the local ref: `git merge b3`.

## Key requirements

- **Keep the plan current:** Only the lead edits the plan, `docs/plans/b3-plan.md`, so never edit it. If the work needs more or less than this brief says, stop and say so in your report, because that changes the scope.
- **Keep the implementation simple and in scope:** This brief is the whole scope. Write the least code that meets its acceptance rules. Give each acceptance rule one test, and put the edge cases of one rule in one table-driven test. Add no option, flag, setting or process code this brief does not name. Make the parity test fail first, by emptying `open_gaps`, and commit that before the code.

## Hard limits

- **Offline only:** No live calls, paid calls, deploys, grants, Genie use, warehouse use, AI Gateway calls, Codex calls or Aura resets.
- **Secrets:** Never read or name `.env`, `.envrc`, `~/.databrickscfg`, `$PHARMA_SECRETS_DIR` or `~/.config/semantic-pharma`.
- **Tests:** No Docker tests, because the full suite runs in CI. Keep the load light, and run only the test files named above.
- **B2 and MAIN:** Never write to, commit in, or run git or tmux against the B2 tree, the main checkout, `main`, `b2`, `b2-start` or the B2 sessions. Never read B2's sealed folder, question files, answer keys or run records, the B3 sealed area, or `semantic-pharma-b3-scratch/`.
- **Data:** Never write under `data/`.
- **Git:** Never write under `.git/info`, change shared git config or start a git gc. Never force-push, and push only `op/b3-knowledge-gaps`. Stage by path.
- **Warehouse:** `1ad956697a680c71` is never touched.
- **Guard:** The guard refuses a bare `eval` path argument, so use a full path. A denied command is a finding. Report it, and do not retry it another way.

## No stalls

- End every script or long command with `< /dev/null`. A stray prompt then gets end of input and exits.
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 900 uv run pytest tests/pharma_eval < /dev/null`. Exit code 124 means the run timed out. Report it.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- Run and probe scripts write one line per step to a log file in scratch. If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Poll GitHub at most once every 60 seconds. `ci_wait.py` already does.
