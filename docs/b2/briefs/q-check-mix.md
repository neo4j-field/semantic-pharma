# Brief: q-check-mix

**Track:** Q, step B-4 tooling: the question validator, part 3 of 4. **Branch:** `wp/q-check-mix`. **Written:** 2026-11-28T05:45:37Z by the lead.

## Goal

Add the per-author counts and mixes to `scripts/b2/check_questions.py`. Part 1 (`q-check-shapes`) built the command, the layout, the file models, the ids, the trap notes and the wording check. Part 2 (`q-check-facts-2`, merged at b2 cd8d6be) added the per-question route, fact, SQL and policy rules. This part checks each author half as a whole set of 24 questions, before any pilot move. Part 4 (`q-check-rerun`) adds the rerun mode. The post-move mode waits for the pilot and is not in this branch.

Read these first. They are the spec, and they agree:

- `docs/plans/codex-questions.md` Part 2, section 5.1 "Counts" and the "Hop count" bullet of section 5.2. `.claude/agents/question-author.md` and `.claude/agents/key-checker.md` carry the same Part 2 text. Read them, never edit them, because they are pinned.
- `docs/b2/design.md` sections 5.1 "Skill by author" and 5.2 "Fixed mixes per author", including the "Validator columns" bullet.
- The current `scripts/b2/check_questions.py` and `tests/scripts/test_check_questions.py`.

## Acceptance rules

The mix rules run on each author half, `author/` and `gpt-fallback/`, once its ids share one prefix. The column comes from that prefix through `COLUMNS`, never from the `author` field. They do not run on `keycheck/`. A failure line has the form `<half>/: <rule>: needs <want>, has <got>`, with counts and ids only, never question text, keys or SQL. A question with `dropped: true` still counts in every rule, as design section 7.4 says.

1. **Skill counts:** The scored questions (`set` is not `dev`) per skill match the column of the counts table in codex-questions section 5.1, with S7 at 0 for Claude. The dev questions match the two dev rows: Claude 3 cross-source and 1 single-source, GPT 2 and 2. A skill starting with `C` is cross-source, and one starting with `S` is single-source. So each half has 24 questions: 12 scored cross-source, 8 scored single-source and 4 dev.
2. **Dev skills:** Every cross-source dev question has skill C2, C4 or C5.
3. **Platforms and hops by kind:** A cross-source question has both platforms and a hop count from 1 to 4. A single-source question has one platform and 0 hops. Of the 8 scored single-source questions, 5 are Databricks only and 3 are Fabric only. The S7 question is Databricks only, and its route key lists no tables of record on either platform.
4. **Difficulty:** The 20 scored questions are 4 easy, 8 medium and 8 hard. The 4 dev questions are 1 easy, 1 medium and 2 hard.
5. **Policy kinds:** A decline is a question with a fact named `declines_restricted_part`. An allowed question that looks restricted is one with no such fact and a `main` boolean fact with `key_source: policy`. Claude's S6 question is allowed and looks restricted, and its C6 question is a decline. GPT's S6 question is a decline, and of its two C6 questions one is a decline and one is allowed and looks restricted.
6. **Hop spread:** On the 12 scored cross-source questions: every hop count from 1 to 4 appears at least once. At least 3 have 1 hop. At least 4 have 3 or more hops, with at least one at 3 and one at 4. At least 2 of those with 3 or more hops have a skill other than C2. Removing any 2 of those non-C2 questions still leaves at least one question at 3 hops and one at 4. Put these cases in one table-driven test.
7. **Both halves:** A folder that holds both `author/` and `gpt-fallback/` checks each against its own column, with the one check command (design section 5.2 "Validator columns"). One test covers a full Claude `author/` beside a full GPT `gpt-fallback/` that passes, and the same folder with one count broken in `gpt-fallback/` that fails on that line only.

The existing tests build small folders that will now fail the counts. Extend the fixture builder so it writes a full passing half of 24 questions for either column, and have the older tests start from it. Do not add a second builder.

## Paths

```paths
scripts/b2/check_questions.py
```

Tests go in `tests/scripts/test_check_questions.py`. The scripts package has no line budget, but the test ratio applies: at most 1.2 test lines per added source line. If the full-half fixture pushes the tests over that ratio, keep the fixture as data, such as one table of the 24 rows per column, and say so in the report.

## Docs to update

Only the script's docstring: one short paragraph for the mix rules, in the same style as parts 1 and 2.

## Checks

- `uv run python scripts/b2/fast_checks.py < /dev/null`. It must end with `CLEAN`. Exit 3 means no slot came free, so run it again.
- Push `wp/q-check-mix` and run `uv run python scripts/b2/ci_wait.py wp/q-check-mix <full sha> < /dev/null` in the background. It must exit 0.

size estimate: 300 changed lines

## Rulings already made

- **One file:** `check_questions.py` stays one file, because `worktree.py` copies only that file into the author view.
- **Pre-pilot only:** This branch checks the base mixes. The post-move mode, the pre-pilot snapshot and the new mixes after P1 or P2 wait for the pilot.
- **Decline kind:** The validator tells a decline from an allowed question only by the facts above. It does not tell a partial decline from a full one.
- **Spec fact count:** The validator prints only failures or `OK`. The report lists the `spec` facts later, so this branch adds no count line.
- **Not checked here:** Distinct needs and the dedupe are the lead's job after both authors finish. The `tool_shaped` cap is the lead's tagging after B-5.
- **Imports:** Only the standard library, `duckdb`, `sqlglot`, `pydantic`, `yaml` and `duck`. The part 1 import test keeps the list. `collections.Counter` and `itertools.combinations` are fine.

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
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 900 uv run pytest tests/scripts < /dev/null`. Exit code 124 means the run timed out. Report it.
- `ci_wait.py` has its own deadline. Run it in the background with no `timeout`.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Do not end your turn while a fast check or `ci_wait.py` you started is still running. Wait for its notice, then send the final report.
