# Brief: r-report-core

**Track:** R, B-9 part 4, the report code on simulated scores, part 1 of 3. **Branch:** `wp/r-report-core`. **Written:** 2026-11-28T08:11:00Z by the lead.

## Goal

`pharma-score report` builds the B2 headline tables from a scores file and the sealed question files, with no number typed by hand. Part 1 covers design section 11.4 tables 1, 2 and 3, with the section 11.2 tests. Later parts add the effort, SQL quality and safety tables (R4 to R7) and then the other section 11.4 tables. The B1 report sections go.

Read these first. They are the spec:

- `docs/b2/design.md` section 11.1 (primary metric), section 11.2 (comparisons, ranges, p-values, Holm, H2 direction, H2 equivalence, H2 outcomes, win, tie and loss) and table 10.1 row F1.
- `docs/b2/inputs/scope-1128/scope-1128.md` sections R3, R9 and R13. **R9 overrides the design's holdout split:** all 40 scored questions form one set, so read "32 eval questions" in section 11 as "the 40 scored questions". The design edit for R9 is a lead edit at the next stage break.
- `docs/plans/fix-benchmarking.md` line 107 (no knowledge-only arm) and lines 111 to 118 (H1 and H2).
- `src/pharma_eval/scoring/report.py`, `src/pharma_eval/scoring/cli.py` (`cmd_report`), `src/pharma_eval/records.py` (`SCORES_COLUMNS`) and `src/pharma_eval/scoring/scoring_files.py` (the `--schemas` layout).

## Acceptance rules

1. **Primary metric (table 1):** Per arm W, D and N, the mean over the 40 scored questions of each question's mean `strict` over its runs, with a 95% percentile bootstrap range. A resample draws questions with replacement and keeps a question's runs together. 10,000 resamples, seed `298895000`. A run flagged F1 counts as 0, as the scorer wrote it. No run is dropped and nothing splits on the `holdout` column.
2. **Paired gaps (table 2):** D minus W, N minus W and D minus N, paired by question, each with its 95% range, its two-sided p of 2 × min(share of resamples ≤ 0, share ≥ 0) capped at 1, its Holm-adjusted p over the three at family alpha 0.05, and its win, tie and loss counts. A tie is an equal per-question mean. H1 passes for a layer arm when its Holm test passes and the gap is above 0. H2 names exactly one of the four section 11.2 outcomes, from its Holm result and its 90% range against the ±0.10 margin, and names the leading arm when its Holm test passes.
3. **Headline table 3 (R3):** H1 on the questions whose question file says `w_answerable: true`, with ranges, as a headline table beside table 2. It is marked descriptive and outside Holm's correction. The tag comes from the question files in the `--schemas` folder, which `cmd_report` takes as a required option.
4. **Fixed text:** The report's first section says B2 has no knowledge-only arm, so a layer win over arm W mixes access to the knowledge with the platform that delivers it. The report also prints this sentence word for word: "Knowledge gaps for scored questions were never fixed after authoring, so layer scores are a floor on what a tuned layer would reach."
5. **Simulated scores:** One test builds simulated scores for 3 arms × 40 questions × 2 runs from a fixed seed, with known per-arm strict rates, plus a `--schemas` fixture folder with the `w_answerable` tags, runs `pharma-score report` on them and checks tables 1 to 3 against values computed in the test. Edge cases go in one table-driven test: an all-tie pair, an F1 run, an H2 outcome per row of the four, and a Holm order where the smallest p fails.

6. **Scorer reads only `--schemas` (R11, added 2026-11-28T08:16:30Z, moved from `r-sealed-inputs`):** One test runs `pharma-score scores --schemas <folder>` to a full run, with exit 0 and the scores rows written. The working folder is set with `monkeypatch.chdir(tmp_path)` and holds no `eval/questions/` and no `eval/golden/` file. Do not edit `src/pharma_eval/scoring/scoring_files.py`.

## Paths

```paths
src/pharma_eval/scoring/report.py
src/pharma_eval/scoring/cli.py
```

Tests go in `tests/pharma_eval/test_scores_report.py`. Do not edit `tests/pharma_eval/test_scoring_cli.py`, which `wp/r-sealed-inputs` owns now.

**Line budget:** The eval package is over its line budget, so this branch must not raise the eval source count. Replace the B1 report sections in `report.py` rather than adding beside them. Keep `bootstrap_ci`, `Estimate` and the table helper if they fit. The other B1 report options of `cmd_report` go with their sections.

## Docs to update

Only the docstrings of `report.py` and the `report` parser help.

## Checks

- `uv run python scripts/b2/fast_checks.py < /dev/null`. It must end with `CLEAN`. Exit 3 means no slot came free, so run it again.
- `timeout 900 uv run pytest tests/pharma_eval/test_scores_report.py < /dev/null`.
- Push `wp/r-report-core` and run `uv run python scripts/b2/ci_wait.py wp/r-report-core <full sha> < /dev/null` in the background. It must exit 0.

size estimate: 380 changed lines

## Rulings already made

- **One set (R9):** All 40 scored questions count in every table. H6, table 8 and every eval and holdout column go. The record's `holdout` field keeps its name (R14), and the report never reads it.
- **B1 report goes:** The B1 sections of `report.py` (context window, replicate drift, fairness flags, governance and cost, unscored runs) go in this branch. The B2 safety, cost and drift tables come back in parts 2 and 3 from the design, not from the B1 code. B1's committed `report.md` files stay as they are.
- **Library:** Use numpy, already a dependency, for the bootstrap. Write Holm's step-down by hand in a few lines only if no installed package already gives it. Add no dependency.
- **Not in this part:** R4 effort ranges, the R5 SQL quality table, the R6 safety table, the R7 lower-bound notes, the infra stop at phase start and the G6 check. Each comes in a later brief.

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
- Add no option, flag, setting, abstraction or process that the plan does not name. `--schemas` on `report` is the one new option.

## No stalls

- End every script or long command with `< /dev/null`. A stray prompt then gets end of input and exits.
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 900 uv run pytest tests/pharma_eval/test_scores_report.py < /dev/null`. Exit code 124 means the run timed out. Report it.
- The full suite runs only in CI. Run only the test files you change locally.
- `ci_wait.py` has its own deadline. Run it in the background with no `timeout`.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Do not end your turn while a fast check or `ci_wait.py` you started is still running. Wait for its notice, then send the final report.
