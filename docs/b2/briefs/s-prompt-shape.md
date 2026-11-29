# Brief: s-prompt-shape

**Track:** S, pre-tag item S-6. **Branch:** `wp/s-prompt-shape`. **Written:** 2026-11-29T01:45Z by the lead.

## Goal

The system prompts break the design rule "One prompt shape" in `docs/b2/design.md`. The rule says every arm uses one prompt template, the arm paragraph lists its tools with a one-line purpose each and no strategy hints, and every prompt ends with the same final-answer section. Today the final-answer rule sits inside `BASE_TEMPLATE` in `src/pharma_eval/agent/prompts.py`, and `WAREHOUSE_SUFFIX`, `NEO4J_SUFFIX` and `DATABRICKS_SUFFIX` carry strategy hints. Make the prompts meet the rule, and add the design test.

Write the failing test first, then the code.

## Acceptance rules

1. **One template:** Every arm's prompt renders as the shared opening, then the arm's tool paragraph, then one shared closing block. Nothing else differs between arms.
2. **Tool paragraph:** Each arm's paragraph lists every tool that arm has, one per line, as `- <tool name>: <one-line purpose>`. A purpose says what the tool returns or does. It gives no order, no "start with", no "prefer", no "only if" and no advice on when to use the tool.
   - Take each arm's tool names from the code that gives the arm its tools, not from a second hand-written list, if that code is in reach of `prompts.py` under the import contracts. If it is not, keep one list per arm in `prompts.py` and say why in the report.
   - The catalog lines in the opening stay shared, because every arm reaches both catalogs.
3. **Shared closing block:** The final-answer rule moves out of the rules list into one closing block that every prompt ends with. Any sentence in today's arm suffixes that is not a tool purpose either moves into the shared text, if it holds for every arm, or is removed. The rule to decline a restricted request and offer the compliant alternative holds for every arm. List each moved or removed sentence in the report.
4. **Memory sentence:** `NEO4J_MEMORY_SENTENCE` stays as it is, added only when `memory_writes` is on. The design test runs with it off.
5. **Design test:** One test renders every arm's prompt and fails when two of them differ outside the tool paragraph. A second, table-driven test checks that no tool paragraph holds a hint word from a short fixed list: `start`, `first`, `prefer`, `only`, `before`, `carefully`. Use synthetic `as_of` values where needed.
6. **Size and scope:** `scripts/live/` does not change, and nothing under `semantic/` changes. The fast check caps test lines added at 1.2 per source line added.

## Paths

```paths
src/pharma_eval/agent/prompts.py
tests/pharma_semantic_databricks/knowledge_parity/test_genie_knowledge.py
tests/pharma_semantic_databricks/test_arm_neutral_text.py
tests/pharma_semantic_neo4j/test_arm_neutral_text.py
```

In `tests/pharma_eval/`, this branch owns `test_loop_runner.py`, `test_prompts.py`, `test_tools.py`, `test_infra.py`, `test_harness_tools.py`, `_gateway_fakes.py` and the `test_llm_gateway_*.py` files, as of 2026-11-29T02:07Z. `wp/s-section-scope` and `wp/s-score-normalize` own the other files there.

## Docs to update

- The `prompts.py` module docstring: say that the prompts follow the design's one prompt shape, and drop the lines it no longer matches.

## Checks

- `uv run python scripts/b2/fast_checks.py < /dev/null` until it ends with `CLEAN`. Exit 3 means no slot came free, so run it again.
- `timeout 600 uv run pytest <each test file you change or add> tests/pharma_eval/test_loop_runner.py < /dev/null`.
- Push `wp/s-prompt-shape` and run `uv run python scripts/b2/ci_wait.py wp/s-prompt-shape <full 40-hex sha> --worktree <your full worktree path> < /dev/null` in the background. It must exit 0.

size estimate: 120 changed lines. Stop and report at 400.

## Rulings already made

- **Scope:** This branch covers item S-6 from daz's ruling received at 01:42:48Z, settled with toq. It is not a layer change. The tools themselves, their names and their descriptions in the layers do not change.
- **P0:** P0 is the first run on the new prompts. The report states that the C-4 pilot used the old ones. The lead records that in the design doc. This branch does not touch the report.
- **Return 1, 2026-11-29T01:57Z:** The tip 0cdcbdd failed the fast check: eval tests 7275 to 7317 against a pinned budget, and 42 test lines for 31 source lines. The budgets do not rise.
  - Pay for the test lines inside `test_prompts.py` and `test_loop_runner.py`. Tighten the two new tests, and remove or fold any `test_loop_runner.py` test that the new tests now cover, such as `test_prompts_carry_date_and_role`, keeping its date and role checks in the shape test. Each cut keeps the checks it replaces.
  - The fast check must end CLEAN on both the line budgets and the test ratio. If it cannot, stop and report the counts.
  - The three semantic test files above are added. `test_both_prompts_point_to_similar_past_answers` asserts the hint that rule 2 removes, so remove it. The two `test_arm_neutral_text.py` files scan `system_prompt("databricks")` and `system_prompt("neo4j")` instead of the removed suffix constants, with the same word checks.
  - Run those three files locally too.
  - The fixed repo path to `arms.yaml` stays. A dry run with another `--config-dir` is under "Later".
- **Return 2, 2026-11-29T02:07Z:** The tip b13f4b8 is still 24 eval test lines over, with no covered test left to cut. `wp/r-report-tables` has merged, so first run `git merge b2`, as the lead asks. Then pay for the lines with cuts in the files this branch owns, such as wrapped test signatures and wrapped imports. Each cut keeps its checks, and the report names each one. The return check after that merge takes `--checked <the sha of your b2 merge commit>`, because that is the merge the lead asked for.
- **No live call:** The tests render prompts only. Nothing calls a model or a warehouse.
- **Never:** Never read or name `.env`, `.envrc`, `~/.databrickscfg`, `$PHARMA_SECRETS_DIR` or `~/.config/semantic-pharma`. Never read the sealed area, `runs-local/` or `eval/results/`. Builders cannot remove untracked files, so make no probe files. Do not merge b2 until the lead asks.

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
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 600 uv run pytest tests/pharma_eval/test_loop_runner.py < /dev/null`. Exit code 124 means the run timed out. Report it.
- The full suite runs only in CI. Run only the test files you change locally.
- `ci_wait.py` has its own deadline. Run it in the background with no `timeout`.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Do not end your turn while a fast check or `ci_wait.py` you started is still running. Wait for its notice, then send the final report.
