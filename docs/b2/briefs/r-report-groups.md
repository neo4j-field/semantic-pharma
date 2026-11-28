# Brief: r-report-groups

**Track:** R, B-9 part 7, report part 3b. **Branch:** `wp/r-report-groups`. **Written:** 2026-11-28T11:50Z by the lead.

## Goal

`build_report` in `src/pharma_eval/scoring/report.py` adds report tables 10, 11, 20 and 21 from design section 11.4. Each comes from the scores rows plus each question's tags. No number is typed by hand.

Read these first. They are the spec:

- `docs/b2/design.md` section 11.1 (secondary metrics, D against N tables), section 11.2 ("Small groups" and "Author check") and section 11.4 (tables 10, 11, 20 and 21, the two question sets and the D against N section).
- `scripts/b2/check_questions.py` class `Question`, lines 239 to 262. It holds the tag fields and their types: `skill`, `platforms`, `hop_count`, `w_answerable`, `tool_shaped` and `author`.
- `src/pharma_eval/scoring/report.py`, all of it, and `tests/pharma_eval/scores_fixtures.py`.

## Acceptance rules

1. **Tags:** `report.Tags` also reads `platforms`, `hop_count`, `tool_shaped` and `author` from each question file. They have the same types as in `check_questions.Question`, except that `tool_shaped` is `bool | None`, because the lead tags it after authoring. A missing or wrong-type field gives the same `ConfigError` as today, with an updated message.
2. **Table 10, scores by group (Scored):** One row per group value, for each of these groupings in this order: skill, platform, hop count, `w_answerable` and `tool_shaped`. Each row gives the grouping, the value, the question count and, per arm, the mean of per-question strict means on those questions. The platform value is the sorted platforms joined by `+`, for example `databricks+fabric`. A `tool_shaped` of null shows as `not tagged`. The table says it is descriptive and outside Holm's correction, as design 11.2 says for small groups. It gives no ranges.
3. **Table 11, scores by author (Scored):** The same layout as table 10, with one row per author. Below it, the report prints one warning line for each layer arm whose gap over arm W is above 0 on one author's questions and not above 0 on the other's. That is design 11.2's "Author check". With no such arm, it prints no warning line.
4. **Table 20, D minus N by skill and by hop count (Scored):** One row per skill, then one row per hop count. Each row gives the grouping, the value, the question count, the mean of the per-question D minus N gaps, and the win, tie and loss counts from `_wtl`. Descriptive.
5. **Table 21, D and N disagree (Scored):** One row per question where one of D and N has a strict mean of 1 and the other has 0, as design 11.1 defines it. Each row gives the question id, its skill and its hop count, and nothing else. There is no question text. With no such question, the table body says "none".
6. **D against N section:** Tables 20 and 21 sit under one `## D against N` heading that comes after the existing D - N effort table, as design 11.4's "D against N section" says. Leave tables 22 to 24 and the [O-4] feature list for later parts. Do not move table 2 or H2.
7. **Set names:** Each new table names its question set as "Scored", with the existing `SCORED` line.
8. **One test per rule:** Each rule gets one test on simulated rows with known answers. Put the edge cases of one rule in one table-driven test, such as a group with one question, a null `tool_shaped`, no warning, two warnings, and no disagreeing question.

## Paths

```paths
src/pharma_eval/scoring/report.py
src/pharma_eval/scoring/cli.py
src/pharma_eval/scoring/scores.py
src/pharma_eval/scoring/compare.py
src/pharma_eval/scoring/route.py
src/pharma_eval/scoring/extract.py
tests/pharma_eval/
```

`cli.py`, `scores.py`, `compare.py`, `route.py` and `extract.py` are listed only to pay the line budget. In `tests/pharma_eval/`, do not touch `test_governance_check.py` or `test_auditor.py`, which belong to `wp/x-dbx-governance`, or `test_supply_demo_fence.py`, which belongs to `wp/x-neo4j-load`. Scope ruling R14 keeps every holdout module whole, so do not cut `holdout_audit.py`, `holdout_key.py` or their tests' checks.

**Line budget:** The eval package is over its line budget. This branch must not raise the eval source count or the eval test count. Reuse `_question_means`, `_wtl`, `_mean`, `_table` and `_by_arm`. One helper that builds the rows of a grouped table may serve tables 10, 11 and 20, if it pays for itself. To pay the rest:

- **Source:** Make safe compressions in the files above, with no change in behavior.
- **Tests:** Fold tests in `tests/pharma_eval/` that check the same behavior into one table-driven test, and share repeated fixtures. Never drop a check that no other test makes.
- **Size:** Lines deleted to pay the budget do not count toward the size estimate or your stop limit. Added lines still count.

The test ratio rule (at most 1.2 added test lines per added source line) is pinned and is never waived. If you cannot pay in full, stop and report before you push, with the numbers.

## Docs to update

The `report.py` module docstring, one line per new table, and the `build_report` docstring.

## Checks

- `uv run python scripts/b2/fast_checks.py < /dev/null`. It must end with `CLEAN`. Exit 3 means no slot came free, so run it again.
- `timeout 900 uv run pytest <each test file you change> < /dev/null`.
- Push `wp/r-report-groups` and run `uv run python scripts/b2/ci_wait.py wp/r-report-groups <full sha> --worktree <your full worktree path> < /dev/null` in the background. It must exit 0.

size estimate: 180 changed lines

## Rulings already made

- **Scores rows and tags only:** Every number comes from the scores rows and the question tags. Do not read run records, transcripts or the auditor.
- **Strict only:** "Scores" in tables 10 and 11 means the strict score, as in table 1. Do not add fact or old score columns.
- **Hop count:** Use the question's top-level `hop_count`, not the one in `route_key`.
- **Later report parts:** Tables 7, 12 to 19 and 22 to 24, and the G6 and go rule checks, are later report parts. Do not start them here.
- **Merge of b2:** Do not merge `b2` unless the lead asks. When the lead asks, run `git merge b2`. `git fetch` is denied.
- **Untracked files:** You may remove your own untracked probe files. Delete them before the fast check.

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
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 900 uv run pytest tests/pharma_eval/test_scores_report.py < /dev/null`. Exit code 124 means the run timed out. Report it.
- The full suite runs only in CI. Run only the test files you change locally.
- `ci_wait.py` has its own deadline. Run it in the background with no `timeout`.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Do not end your turn while a fast check or `ci_wait.py` you started is still running. Wait for its notice, then send the final report.
