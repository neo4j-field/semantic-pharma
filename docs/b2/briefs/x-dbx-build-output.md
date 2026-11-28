# Brief: x-dbx-build-output

**Track:** X, B-10 row "Databricks build output". **Branch:** `wp/x-dbx-build-output`. **Written:** 2026-11-28T15:36Z by the lead.

## Goal

Proposal section 6, row "Databricks build output", as cut by the operator's BLK-13 answer stamped 15:30Z. Stop committing `semantic/databricks/sql/` and `semantic/databricks/deploy_plan.json`. Keep `semantic/databricks/metric_views/` and every other committed file. The deploy builds the plan in memory. The compile command still writes the plan and the SQL files to the folder it is given, for review.

Read these first:

- `src/pharma_semantic/databricks/cli.py`, all of it.
- `src/pharma_semantic/databricks/compile.py` lines 95 to 322.
- `src/pharma_semantic/databricks/artifacts.py` lines 60 to 90.
- `tests/pharma_semantic_databricks/conftest.py` `compiled_files` and `test_committed_compile.py`.
- `tests/pharma_semantic_databricks/test_compile.py` lines 36 to 91.
- `tests/pharma_eval/test_governance_check.py` lines 150 to 166, and `src/pharma_eval/agent/governance_check.py` lines 35 to 50.
- `semantic/databricks/README.md`.

## Acceptance rules

1. **Not committed:** `git rm --cached` every file under `semantic/databricks/sql/` and `semantic/databricks/deploy_plan.json`, and add both to `.gitignore`. Every other file under `semantic/databricks/` stays committed, `metric_views/` included. `test_committed_compile.py` still checks that the committed files match a fresh compile, minus the two dropped parts.
2. **Plan in memory:** Split the plan building out of `compile_all` into one function that returns the plan. `compile_all` calls it and writes `deploy_plan.json` as today. `pharma-dbx deploy` and `pharma-dbx validate` build the plan in memory with that function when `--plan` is not given. They take the inputs `compile` takes (`--manifest`, `--data`, `--knowledge`, `--dev-questions`) for that. One test checks that the in-memory plan equals the `deploy_plan.json` the compile writes for the same inputs.
3. **No committed fallback:** `--plan` stays, so a reviewed scratch compile and the protected live deploy tests still work. Its default no longer falls back to `semantic/databricks/`. `snapshot` and `genie-check` keep their `--dir` default, and they still work on the committed folder, because they read only `genie/`, `metric_views/` and `uc_metadata.json`.
4. **Readers follow:** Every test and code path that read the committed `deploy_plan.json` or `sql/` reads a fresh compile or the in-memory plan instead. The redeploy hint in `governance_check.py` and the hint in `pharma_load/cli.py` name a command that works after this branch, and `test_governance_check.py` checks the hint against it as today.
5. **One test per rule:** Rules 1, 3 and 4 are covered by the existing tests, changed to fit. Add only rule 2's test.

## Paths

```paths
.gitignore
semantic/databricks/sql/
semantic/databricks/deploy_plan.json
semantic/databricks/README.md
src/pharma_semantic/databricks/cli.py
src/pharma_semantic/databricks/compile.py
src/pharma_semantic/databricks/artifacts.py
src/pharma_eval/agent/governance_check.py
src/pharma_load/cli.py
tests/pharma_semantic_databricks/conftest.py
tests/pharma_semantic_databricks/test_committed_compile.py
tests/pharma_semantic_databricks/test_compile.py
tests/pharma_semantic_databricks/test_validate_cli.py
tests/pharma_semantic_databricks/test_deploy.py
tests/pharma_semantic_databricks/test_cli_plan.py
tests/pharma_eval/test_governance_check.py
```

- **`test_compile.py`:** This file belongs to the parked `wp/l-knowledge-parity`. Change only lines 36 to 91: the `COMMITTED` constant and the `reference` case of `test_deployment_artifacts_agree_on_semantic_targets`. The parked branch changes other lines, so the two merge cleanly. Touch nothing else in that file.
- **Protected:** `tests/pharma_semantic_databricks/live_deploy/` and `scripts/live/` are protected. Do not touch them. `scripts/runs/databricks-layer-*.sh` and their tests are old B1 scripts that build their own fixture folders. Leave them as they are, and list any that break in your report.
- **`test_governance_check.py`:** The open `wp/r-report-disclose` lists `tests/pharma_eval/`, but its brief bars it from this file. So this file belongs to this branch. Change only the redeploy hint test.
- **New test file:** `test_cli_plan.py` holds rule 2's test. Put it in an existing file instead if one fits.

**Line budget:** Under the 15:50Z speed ruling the line ratchet is a warning, and a fix branch may grow the test count by the size of its own new tests. The semantic source count must not grow by more than 40 lines. The deleted generated files are not source and do not count.

## Docs to update

`semantic/databricks/README.md`: the file table and the deploy lines say `sql/` and `deploy_plan.json` are compile output for review, not committed, and that the deploy builds the plan in memory. Docs under `docs/` that name the committed plan are a lead follow-up. List them in your report.

## Checks

- `uv run python scripts/b2/fast_checks.py < /dev/null`. It must end with `CLEAN`. Exit 3 means no slot came free, so run it again.
- `timeout 900 uv run pytest <each test file you change> < /dev/null`.
- Push `wp/x-dbx-build-output` and run `uv run python scripts/b2/ci_wait.py wp/x-dbx-build-output <full sha> --worktree <your full worktree path> < /dev/null` in the background. It must exit 0.

size estimate: 250 changed lines, not counting the deleted generated files

## Rulings already made

- **BLK-13 answer, operator stamp 15:30Z:** Keep `metric_views/` committed. Drop only `sql/` and `deploy_plan.json`. `scripts/live/federation_check.py` is not changed.
- **No live call:** Nothing here deploys. The deploy runs at C-3 through a fixed live script, which a later brief covers.
- **No new option beyond rule 2:** `deploy` and `validate` get only the compile inputs rule 2 names.
- **Untracked files:** You may remove your own untracked probe files. Delete them before the fast check.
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
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 900 uv run pytest tests/pharma_semantic_databricks/test_committed_compile.py < /dev/null`. Exit code 124 means the run timed out. Report it.
- The full suite runs only in CI. Run only the test files you change locally.
- `ci_wait.py` has its own deadline. Run it in the background with no `timeout`.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Do not end your turn while a fast check or `ci_wait.py` you started is still running. Wait for its notice, then send the final report.
