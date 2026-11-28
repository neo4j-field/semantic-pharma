# Brief: x-stage-mypy-o6

**Track:** X, the Stage mypy fix after the stage O6 checkpoint. **Branch:** `wp/x-stage-mypy-o6`. **Written:** 2026-11-28T22:24:43Z by the lead.

## Goal

The stage O6 checkpoint push, b2 f740c5d, is red only on Stage mypy, in CI run 46196128237. Full mypy found 3 errors in 3 test files. Fix them so full mypy is clean, with no behavior change.

## The errors, from the CI log

```
tests/pharma_semantic_databricks/live_deploy/test_sql_and_genie.py:177: error: Call to untyped function "GenieAPI" in typed context  [no-untyped-call]
tests/pharma_semantic_databricks/live_deploy/test_sql_and_genie.py:177: note: Error code "no-untyped-call" not covered by "type: ignore[assignment]" comment
tests/scripts/test_live_bench.py:47: error: "append" of "list" does not return a value (it only ever returns None)  [func-returns-value]
tests/scripts/test_question_set.py:18: error: Dict entry 2 has incompatible type "str": "int"; expected "str": "str"  [dict-item]
Found 3 errors in 3 files (checked 365 source files)
```

## Acceptance rules

1. `uv run mypy < /dev/null` ends with `Success: no issues found`.
2. Each fix is the smallest typed change on the named line or its local helper. Prefer a real type fix to a `type: ignore`. Where an ignore is the only fix, as for the untyped SDK constructor, name the exact error code.
3. No test changes what it checks. Every test in the three files still passes.
4. No new test, because this branch changes types only.

## Paths

```paths
tests/pharma_semantic_databricks/live_deploy/test_sql_and_genie.py
tests/scripts/test_live_bench.py
tests/scripts/test_question_set.py
```

## Docs to update

None.

## Checks

- `uv run python scripts/b2/fast_checks.py < /dev/null` until it ends with `CLEAN`. Exit 3 means no slot came free, so run it again.
- After the fast check, run `timeout 900 uv run mypy < /dev/null` and put its last line in your report.
- `timeout 600 uv run pytest tests/pharma_semantic_databricks/live_deploy/test_sql_and_genie.py tests/scripts/test_live_bench.py tests/scripts/test_question_set.py < /dev/null`.
- Push `wp/x-stage-mypy-o6` and run `uv run python scripts/b2/ci_wait.py wp/x-stage-mypy-o6 <full 40-hex sha> --worktree <your full worktree path> < /dev/null` in the background. It must exit 0.

size estimate: 10 changed lines

## Rulings already made

- **Stage mypy rule:** This branch merges before any other code. It needs no `blocked.md` entry.
- **Never:** Never read or name `.env`, `.envrc`, `~/.databrickscfg`, `$PHARMA_SECRETS_DIR` or `~/.config/semantic-pharma`. Builders cannot remove untracked files, so make no probe files.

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
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 900 uv run mypy < /dev/null`. Exit code 124 means the run timed out. Report it.
- The full suite runs only in CI. Run only the test files you change locally.
- `ci_wait.py` has its own deadline. Run it in the background with no `timeout`.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Do not end your turn while a fast check or `ci_wait.py` you started is still running. Wait for its notice, then send the final report.
