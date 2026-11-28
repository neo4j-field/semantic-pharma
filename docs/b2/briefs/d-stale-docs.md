# Brief: d-stale-docs

**Track:** lead docs, the stale command lines from the "Later" list. **Branch:** `wp/d-stale-docs`. **Written:** 2026-11-28T10:56:33Z by the lead.

## Goal

The project docs still describe commands and files that B2 branches removed or changed. Make each stale line below match the code on `b2` as it is now. Change docs only. Change no rule.

These lines are stale, from the review reports the audit log records. Line numbers are from when each report was written, so find each line by its text:

- **`docs/pipeline.md` section 5, Evaluate:** It still describes batches, `eval/results/<batch>/`, `--results-root`, replicate blocks with a default of 5 and seed 0, the old exit codes, `eval/questions/questions.yaml` as the input and the B1 pilot, freeze and batch gates. Describe `pharma-bench manifest --plan` and `pharma-bench run --plan` as `src/pharma_eval/bench.py` and `src/pharma_eval/agent/plan.py` define them: the plan file's inputs, where records go, re-runs, the infra stop and the exit codes.
- **`docs/pipeline.md` section 6, Score:** It still describes `grade` and the grader, the old `scores` rule and a `report` with per-category tables, seed 0 and no `--schemas`. Describe the `pharma-score` commands that `src/pharma_eval/scoring/cli.py` defines now, with their real options. For `report`, name the tables it builds today from the `report.py` module docstring, and the seed and resample count from `report.py`.
- **`docs/pipeline.md`, other lines:** `schedule` and `--layer-snapshot` mentions, and the Phase status line, which still says B1 has not run. B1 is done. Say so, and point to `docs/plans/fix-benchmarking-plan.md` for B2.
- **`docs/walkthrough.md`:** the lines on `schedule` and `--layer-snapshot`, the `replay-grader` and `replay.py` lines, the deleted grader files, the lines on `supply.py`, and the arm N tool list. Arm N's tools are now `get_context`, `get_reference` and `check_policy` (ruling O-5). Check each against `src/`.
- **`docs/evaluation.md`:** the line on the deleted grader files.
- **`docs/architecture.md`:** the two lines that say scoring "replays experiment 1".
- **`docs/runbooks/local-dev.md`:** the line on `schedule` or `--layer-snapshot`.
- **`docs/knowledge-layers.md`:** the line on `schedule` or `--layer-snapshot`.
- **`docs/runbooks/eval-and-teardown.md`:** only the two lines that describe `report` or the B1 report tables. The rest of this runbook, the batch steps, is rewritten with B-10 when `scripts/runs/` changes. Do not touch it here.

## Acceptance rules

1. **Each line matches the code:** Every command, option, path, default and exit code that a changed line names exists on `b2` as written. Name the source file and line for each one in your report.
2. **Only stale lines change:** A line that is still true stays as it is. Do not reword whole sections.
3. **No B2 rules copied in:** Point to `docs/b2/design.md` for a rule instead of restating it.
4. **History stays history:** Do not change `docs/analysis-plan.md`, `docs/runs/`, `docs/plans/` or `docs/b2/`. They record B1 or B2 as it was planned.
5. **Writing:** Load the `no-emdash` skill before you write.
6. **No tests:** This branch changes docs only and adds no test.

## Paths

```paths
docs/pipeline.md
docs/walkthrough.md
docs/evaluation.md
docs/architecture.md
docs/runbooks/local-dev.md
docs/knowledge-layers.md
docs/runbooks/eval-and-teardown.md
```

## Docs to update

The files above.

## Checks

- `uv run python scripts/b2/fast_checks.py < /dev/null`. It must end with `CLEAN`. Exit 3 means no slot came free, so run it again.
- Push `wp/d-stale-docs` and run `uv run python scripts/b2/ci_wait.py wp/d-stale-docs <full sha> --worktree <your full worktree path> < /dev/null` in the background. It must exit 0. Some tests read docs, so the CI run matters even for a docs branch.

size estimate: 150 changed lines

## Rulings already made

- **Runbook batch steps:** They wait for B-10, as rule 4 of the r-bench-run ruling says (audit log, 05:48:33Z).
- **`r-report-routes` is open:** It adds tables 4, 5, 6 and 9 to `report.py`. Describe the report as it is on `b2` now. The lead updates the table list after that branch merges.
- **Merge of b2:** Do not merge `b2` unless the lead asks. When the lead asks, run `git merge b2`. `git fetch` is denied.

## Key requirements

### Keep the plan current

- Only the lead edits the plan. It holds the status of every phase.
- The lead updates the plan when a phase starts, when a checklist item is done, when a track stops and when a phase ends. Each update carries the time from `date -u`.
- Adding or removing work changes the scope, so it goes to `docs/b2/blocked.md`, not into the plan. A builder reports such a need to the lead in its report.
- The lead does not start the next phase until the plan shows the current one Complete or Blocked.

### Keep the implementation simple and in scope

- The proposal's section 6 list and section 9 steps are the whole scope. An idea outside them goes in your report as a follow-up, and the lead puts it under "Later" in the audit log.
- Write the least change that meets the acceptance rules above.
- Each acceptance rule gets one test. Edge cases of one rule go in one table-driven test. This branch adds none, by rule 6.
- Add no option, flag, setting, abstraction or process that the plan does not name.

## No stalls

- End every script or long command with `< /dev/null`. A stray prompt then gets end of input and exits.
- Wrap every run that can take more than a minute in `timeout`. Exit code 124 means the run timed out. Report it.
- The full suite runs only in CI.
- `ci_wait.py` has its own deadline. Run it in the background with no `timeout`.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Do not end your turn while a fast check or `ci_wait.py` you started is still running. Wait for its notice, then send the final report.
