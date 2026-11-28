# Brief: r-sealed-inputs

**Track:** R, scope rulings R10 and R11 (B-9 runner follow-up). **Branch:** `wp/r-sealed-inputs`. **Written:** 2026-11-28T08:06:37Z by the lead.

## Goal

All 40 scored questions load from the sealed folder through one named input, and a scored run loads no default, eval or B1 file. For the runner, all 40 go in the plan's `holdout_questions`, each flagged `holdout: true`, and `questions` may be empty. For the scorer, `extract` and `scores` already take the keys only through `--schemas`, so this branch only adds the test that proves it.

Read these first. They are the spec:

- `docs/b2/inputs/scope-1128/scope-1128.md`, the "Building branches" ruling at the top, R10, R11 and R14.
- `src/pharma_eval/agent/plan.py` (`Plan`, line 65), `src/pharma_eval/bench.py` (line 59), `src/pharma_eval/agent/cli.py` (`load_question_sets`, line 122) and `src/pharma_eval/agent/manifest.py` (`holdout_sha256`).
- `src/pharma_eval/scoring/cli.py` (`cmd_extract`, `cmd_scores`) and `src/pharma_eval/scoring/scoring_files.py`.
- `tests/pharma_eval/test_plan.py` and `tests/pharma_eval/test_scoring_cli.py`.

## Acceptance rules

1. **Empty eval list:** A plan with `questions: []` and a non-empty `holdout_questions` list validates. A plan with both lists empty fails with a `ConfigError` that names `questions`. Extend the existing plan validation test table with these two rows.
2. **Runner reads only the named files:** A `pharma-bench run --plan` on a plan with `questions: []` and holdout files under `holdout_dir` runs, in a working folder that holds no `eval/questions/` and no `eval/golden/` file. Every record carries `holdout: true`. Use the existing bench test fakes. Extend an existing bench run test if one fits, else add one.
3. **Moved out (lead ruling 2, 2026-11-28T08:16:30Z):** The proof that `scores` reads only `--schemas` is now rule 6 of `r-report-core`. This branch does not touch `tests/pharma_eval/test_scoring_cli.py`. It pays its net eval test lines only by deleting redundant lines in `test_plan.py` and `test_bench.py`.

## Paths

```paths
src/pharma_eval/agent/plan.py
```

Tests go in `tests/pharma_eval/test_plan.py`, the bench run test file and `tests/pharma_eval/test_scoring_cli.py`.

**Line budget:** The eval package is over its line budget, so this branch must not raise the eval source count. Offset any added line inside `plan.py`. One way is to fold the new rule into the existing `_holdout_files_in_the_folder` validator.

## Docs to update

None. The design and plan edits for R10 are lead edits at the next stage break.

## Checks

- `uv run python scripts/b2/fast_checks.py < /dev/null`. It must end with `CLEAN`. Exit 3 means no slot came free, so run it again.
- `timeout 900 uv run pytest tests/pharma_eval/test_plan.py tests/pharma_eval/test_scoring_cli.py < /dev/null`, plus the bench test file you change.
- Push `wp/r-sealed-inputs` and run `uv run python scripts/b2/ci_wait.py wp/r-sealed-inputs <full sha> < /dev/null` in the background. It must exit 0.

size estimate: 80 changed lines

## Rulings already made

- **Names stay (R14):** `holdout_dir`, `holdout_sha256`, `holdout_questions` and the record's `holdout` field keep their names. No holdout module is deleted.
- **No split:** Nothing in the runner or the scorer splits, filters or caps on the holdout flag. If you find such a split on the scored path, report it. Do not fix it in this branch.
- **No new fallback:** Add no default path. The scorer's `audit` and `holdout-audit` commands keep their B1 options as they are. They are not the scored path.
- **Question format:** The runner keeps reading the question set files it reads today. How the sealed per-question files become those files is not in this branch.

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
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 900 uv run pytest tests/pharma_eval/test_plan.py < /dev/null`. Exit code 124 means the run timed out. Report it.
- The full suite runs only in CI. Run only the test files you change locally.
- `ci_wait.py` has its own deadline. Run it in the background with no `timeout`.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Do not end your turn while a fast check or `ci_wait.py` you started is still running. Wait for its notice, then send the final report.
