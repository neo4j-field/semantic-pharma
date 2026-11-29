# Brief: d-stale-docs-3

**Track:** lead docs, the third pass on the stale lines from the "Later" list. **Branch:** `wp/d-stale-docs-3`. **Written:** 2026-11-28T15:14Z by the lead.

## Goal

Some project docs lines still describe commands, files, columns and gates that B2 branches removed or changed. Make each stale line below match the code on `b2` as it is now. Change docs only. Change no rule.

The audit log lists these lines from the `d-stale-docs-2` build and review and the `r-report-core` review. Line numbers are from when each report was written, so find each line by its text:

- **`docs/architecture.md`:** Lines 87 and 238 name `pharma-eval run`, which `pharma-bench run --plan` replaced. Line 98 names batches. Line 131 says the compile writes all but the README.
- **`docs/evaluation.md`:**
  - **Lines 129-130 and 134:** They still describe `grader_score` and the SQL cap.
  - **Line 129:** It says an infra run gets "no score", but `src/pharma_eval/scoring/scores.py` writes 0.0 with the verdict `infra_error`.
  - **Lines 122, 134-135, 149, 194-195, 198, 231, 237-238, 257 and 291-294:** They are stale.
  - **Line 246:** It says "no p-values", though Holm's correction now applies. Point to `docs/b2/design.md` section 11.2.
- **`docs/runbooks/eval-and-teardown.md`:** Lines 348, 376, 426 and 431 are stale. Line 351's `scores` command lacks `--schemas`, and the prose above it is stale.
- **`docs/pipeline.md`:** Lines 41, 67 and 133 name the B1 gates G2 to G4. Line 164 describes `report` without `--schemas`.
- **`docs/walkthrough.md`:** Lines 249 and 338 are stale.

## Acceptance rules

1. **Each line matches the code:** Every command, option, path, column, default and exit code that a changed line names exists on `b2` as written. Name the source file and line for each one in your report.
2. **Only stale lines change:** A line that is still true stays as it is. Do not reword whole sections.
3. **No B2 rules copied in:** Point to `docs/b2/design.md` for a rule instead of restating it.
4. **History stays history:** Do not change `docs/analysis-plan.md`, `docs/runs/`, `docs/plans/` or `docs/b2/`. They record B1 or B2 as it was planned.
5. **Writing:** Load the `no-emdash` skill before you write.
6. **No tests:** This branch changes docs only and adds no test.

## Paths

```paths
docs/architecture.md
docs/evaluation.md
docs/runbooks/eval-and-teardown.md
docs/pipeline.md
docs/walkthrough.md
```

## Docs to update

The files above.

## Checks

- `uv run python scripts/b2/fast_checks.py < /dev/null`. It must end with `CLEAN`. Exit 3 means no slot came free, so run it again.
- Push `wp/d-stale-docs-3` and run `uv run python scripts/b2/ci_wait.py wp/d-stale-docs-3 <full sha> --worktree <your full worktree path> < /dev/null` in the background. It must exit 0. Some tests read docs, so the CI run matters even for a docs branch.

size estimate: 120 changed lines

## Rulings already made

- **Report table lists:** The report's table lists in `pipeline.md`, `walkthrough.md` and `eval-and-teardown.md` wait for the last report part. Do not change them here.
- **Neo4j lines:** The lines that name `pharma-neo render` wait until `x-neo4j-load` merges. Do not change them here.
- **Source files:** Docstrings and scripts, such as `scripts/runs/benchmark-phase.sh`, are not docs. Do not change them.
- **Runbook batch steps:** They wait for B-10, as rule 4 of the r-bench-run ruling says (audit log, 05:48:33Z). Leave the runbook's batch steps, its Holdout bullet and its `grader_score` bullet as they are.
- **Merge of b2:** Do not merge `b2` unless the lead asks. When the lead asks, run `git merge b2`. `git fetch` is denied.
- **The `eval` word:** The guard reads any `eval` in a command as the shell builtin. A `grep`, `git grep` or `git ls-files` whose pattern or path holds `eval` is denied. Use the Read tool on `docs/evaluation.md` and on paths under `src/pharma_eval/`.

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
