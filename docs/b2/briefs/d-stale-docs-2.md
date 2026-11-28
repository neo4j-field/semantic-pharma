# Brief: d-stale-docs-2

**Track:** lead docs, the second pass on the stale lines from the "Later" list. **Branch:** `wp/d-stale-docs-2`. **Written:** 2026-11-28T12:03Z by the lead.

## Goal

Some project docs lines still describe commands, files and gates that B2 branches removed or changed. Make each stale line below match the code on `b2` as it is now. Change docs only. Change no rule.

The audit log lists these lines from the `d-stale-docs` and `x-dbx-governance` reviews. Line numbers are from when each report was written, so find each line by its text:

- **`docs/architecture.md`:** Lines 35, 93, 100-101, 133, 186, 203 and 225-226 still name the grader, `--results-root`, batches or the old freeze check. Line 193 names generated governance.
- **`docs/evaluation.md`:** Lines 150, 156, 161-168, 193, 197, 244 and 272 still name batches, `--results-root`, `grade`, `grades.jsonl`, seed 0 or the schedule. The grader section at 161-163 is still in the present tense; put it in the past tense as B1 history, or point to the code that replaced it. Line 145 names generated governance.
- **`docs/runbooks/eval-and-teardown.md`:**
  - **Lines 47 and 362:** They are stale.
  - **Report command:** It lacks `--schemas`.
  - **Lines 354-355 and 370:** They still describe the grader. Change them to match the code.
  - **What not to touch:** the batch steps, and the Holdout and `grader_score` bullets. They wait for B-10.
- **`docs/pipeline.md:11`:** It still names the B1 gates G1 to G5. Point to `docs/b2/design.md` for the B2 gates instead.
- **`docs/walkthrough.md`:** It has no entries for `holdout_audit`, `scoring_files` or the `audit_*` modules. Add one short entry for each, in the style of the entries around it. Lines 155 and 236 name generated governance.
- **`docs/knowledge-layers.md:147-148`:** These lines name generated governance.

Governance is now two hand-written files, `semantic/databricks/governance/40_governance.sql` and `41_governance_abac.sql`. The compile reads them, as `src/pharma_semantic/databricks/governance.py` and `semantic/databricks/README.md` say, and `tests/pharma_semantic_databricks/test_governance.py` checks them against the knowledge.

## Acceptance rules

1. **Each line matches the code:** Every command, option, path, default and exit code that a changed line names exists on `b2` as written. Name the source file and line for each one in your report.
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
docs/knowledge-layers.md
```

## Docs to update

The files above.

## Checks

- `uv run python scripts/b2/fast_checks.py < /dev/null`. It must end with `CLEAN`. Exit 3 means no slot came free, so run it again.
- Push `wp/d-stale-docs-2` and run `uv run python scripts/b2/ci_wait.py wp/d-stale-docs-2 <full sha> --worktree <your full worktree path> < /dev/null` in the background. It must exit 0. Some tests read docs, so the CI run matters even for a docs branch.

size estimate: 120 changed lines

## Rulings already made

- **Report table lists:** The report's table lists in `pipeline.md`, `walkthrough.md` and `eval-and-teardown.md` wait until report parts 3b and 3c merge. Do not change them here.
- **Neo4j lines:** The lines that name `pharma-neo render` wait until `x-neo4j-load` merges. Do not change them here.
- **`scoring/cli.py` docstrings:** They are source files and belong to `wp/r-report-groups`. Do not change them.
- **Runbook batch steps:** They wait for B-10, as rule 4 of the r-bench-run ruling says (audit log, 05:48:33Z).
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
