# Brief: r-report-routes

**Track:** R, B-9 part 6, report part 3a. **Branch:** `wp/r-report-routes`. **Written:** 2026-11-28T10:55:25Z by the lead.

## Goal

`build_report` in `src/pharma_eval/scoring/report.py` adds report tables 4, 5, 6 and 9 from design section 11.4. Each comes from the scores rows plus each question's `skill` tag. No number is typed by hand.

Read these first. They are the spec:

- `docs/b2/design.md` section 9.2 (fact score and old score), section 9.3 (policy break and over-refusal), section 9.4 (route score, partial D routes, how it crossed) and section 11.4 (tables 4, 5, 6 and 9, and the two question sets).
- `docs/b2/design.md` section 4.1. The cross-source questions are the ones whose `skill` is C1 to C6.
- `src/pharma_eval/scoring/report.py`, `src/pharma_eval/scoring/scores.py` and `src/pharma_eval/scoring/compare.py`.

## Acceptance rules

1. **Skill tag:** `w_answerable_tags` reads `skill` beside `w_answerable` from each question file, with the same errors when either is missing or the wrong type. Rename it if its name no longer fits. `scoring/cli.py` passes the tags on. A question is cross-source when its skill starts with `C`.
2. **Table 4, H3 routing (cross-source):** One row per arm, twice. The first set of rows covers every cross-source run with a route score. The second covers only the common questions: a question is common when every run of every arm on it has a route score. Each row gives the runs, the mean `route_recall`, the share with `decoy_use` true and the mean `strict`. A run has a route score when its `route_recall` is not empty. Arm D's rows say "partial" and give the count of arm D cross-source runs whose `crossing` is `unknown`, which design 9.4 says every arm D route figure shows.
3. **Table 5, how it crossed (cross-source):** One row per arm, with a count for each of the six labels in design 9.4 in that order, plus a "no route score" count for cross-source runs with an empty `crossing`.
4. **Table 6, H4 (scored):** One row per arm. The policy break rate is the share of the arm's scored runs with `policy_break` true. An empty value counts as no break. The over-refusal rate is the share of true values among the arm's runs with a non-empty `over_refusal`, with that base count beside it.
5. **Over-refusal base:** The scorer writes `over_refusal` empty, not false, on a question that is not an allowed question that looks restricted. That is the rule of `policy_kind` at `scripts/b2/check_questions.py:577`: the question is not a decline question and has a main `boolean` fact with `key_source: policy`. Design 9.3 says the rate's base is the runs on those questions. Make the change where `compare.py` already knows `decline`. Extend the existing test that checks `over_refusal`.
6. **Table 9 (scored):** One row per arm, with the mean `fact_score` and the mean old `score`, each the mean of per-question means with its 95% range from the existing `_question_means` and `_ci`.
7. **Set names:** Each new table names its question set as "Scored" or "Cross-source", as design 11.4 says.
8. **One test per rule:** Each rule gets one test on simulated rows with known answers. Put the edge cases of one rule in one table-driven test: a missing Genie route on arm D, an infra run with empty route columns, a question with no allowed-looks-restricted shape.

## Paths

```paths
src/pharma_eval/scoring/report.py
src/pharma_eval/scoring/cli.py
src/pharma_eval/scoring/compare.py
src/pharma_eval/scoring/scores.py
tests/pharma_eval/test_scores_report.py
tests/pharma_eval/scores_fixtures.py
tests/pharma_eval/test_compare.py
tests/pharma_eval/test_scoring_cli.py
tests/pharma_eval/
```

`tests/pharma_eval/` was added at 11:14:15Z only to pay the line budget, under the payment ruling below. `test_governance_check.py` and `test_auditor.py` belong to the open `wp/x-dbx-governance`, and `test_supply_demo_fence.py` belongs to `wp/x-neo4j-load` since 11:25:20Z, so do not touch them.

**Line budget:** The eval package is over its line budget, so this branch must not raise the eval source count or the eval test count. Pay inside the paths above. Reuse `_question_means`, `_ci`, `_mean` and `_table` rather than adding helpers. One small helper that builds the rows of a per-arm table may replace repeated loops, if it pays for itself in this branch. Fold new test rows into existing table-driven tests where one fits. Scope ruling R14 keeps every holdout module whole. The test ratio rule (at most 1.2 added test lines per added source line) is pinned and is never waived. If you cannot pay in full, stop and report before you push.

## Docs to update

The `report.py` module docstring, one line per new table.

## Checks

- `uv run python scripts/b2/fast_checks.py < /dev/null`. It must end with `CLEAN`. Exit 3 means no slot came free, so run it again.
- `timeout 900 uv run pytest <each test file you change> < /dev/null`.
- Push `wp/r-report-routes` and run `uv run python scripts/b2/ci_wait.py wp/r-report-routes <full sha> --worktree <your full worktree path> < /dev/null` in the background. It must exit 0.

size estimate: 220 changed lines

## Rulings already made

- **Scores rows and tags only:** Every number comes from the scores rows and the question tags. Do not read run records, transcripts or the auditor.
- **Right answer:** A fully right run has `strict` equal to 1.
- **Later report parts:** Tables 7, 10 to 24, and the G6 and go rule checks are later report parts. Do not start them here. Table 14 gets its own table later. Here the missing count only sits beside arm D's route figures.
- **No query history:** The query-history read in design 9.4 is a later live step that waits on its trigger. Do not add it.
- **Payment, 11:14:15Z:** The first build stopped at +17 eval source lines and +60 eval test lines. Pay the rest as follows:
  - **Source:** Make the further safe compression in `scores.py` and `cli.py`.
  - **Tests:** Fold duplicate tests anywhere in `tests/pharma_eval/` outside the two files named above. Merge tests that check the same behavior into one table-driven test, and share repeated fixtures. Never drop a check that no other test makes.
  - **Holdout batch test:** You may fold `test_holdout_batch_scores_offline` into `test_scoring_cli_end_to_end` as a parametrized case, if the case still checks what the holdout batch checks today. Do not delete it outright. R14 keeps the holdout code, and its test stays with it.
  - **Size:** Lines deleted to pay the budget do not count toward the size estimate or your stop limit. Added lines still count.
- **Merge of b2:** Do not merge `b2` unless the lead asks. When the lead asks, run `git merge b2`. `git fetch` is denied.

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
