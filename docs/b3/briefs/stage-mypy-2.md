# Brief: stage-mypy-2

Branch `op/b3-stage-mypy-2`. Track: Stages, the Stage mypy fix. The lead wrote this brief at 2026-11-29T21:26Z. The O4 stage-end full run, 46311826781 on `d94a6c4f`, is red only in its Stage mypy job. By the Stage mypy rule, this fix merges before any other code.

## Goal

Full mypy finds 4 errors in 2 files. They came in with `uc-context`. The fast check runs strict mypy only on the kit folders, so it did not see them. This branch fixes the 4 errors and changes no behavior.

The log lines, word for word:

```
src/pharma_semantic/databricks/tools.py:477: error: Exception type must be derived from BaseException (or be a tuple of exception classes)  [misc]
tests/pharma_semantic_databricks/test_tools.py:181: error: Incompatible types in assignment (expression has type "tuple[Any, ...]", variable has type "str")  [assignment]
tests/pharma_semantic_databricks/test_tools.py:182: error: Argument 1 to "append" of "list" has incompatible type "str"; expected "tuple[Any, ...]"  [arg-type]
tests/pharma_semantic_databricks/test_tools.py:451: error: "object" has no attribute "__iter__"; maybe "__dir__" or "__str__"? (not iterable)  [attr-defined]
Found 4 errors in 2 files (checked 371 source files)
```

## Acceptance rules

1. **Full mypy is clean:** `uv run mypy < /dev/null` ends with `Success: no issues found`.
   - **`tools.py:477`:** `uc_get_context` still catches `ToolInputError` and every type in `self.error_types`, and it returns the same error result. A one-line form is enough, such as a tuple concatenation in the `except` clause. Do not add `type: ignore`.
   - **`test_tools.py:181` and `182`:** The loop at line 173 already binds `key` as a string, so line 181 reuses the name for a tuple. Rename the tuple. The rows it appends do not change.
   - **`test_tools.py:451`:** Make the set's input typed as rows, so `known` holds the same values as now. Do not add `type: ignore`.
2. **No behavior change:** No test changes what it checks. Every existing test passes unchanged in meaning, so this branch adds no new test. The fix is type-only.

## Paths

```paths
src/pharma_semantic/databricks/tools.py
tests/pharma_semantic_databricks/test_tools.py
```

Touch no other file.

## Checks

- `timeout 900 uv run pytest tests/pharma_semantic_databricks/test_tools.py < /dev/null`.
- The fast check, `uv run python scripts/b2/fast_checks.py < /dev/null`, must say CLEAN. Exit 3 means no slot came free, so run it again.
- Then run `timeout 900 uv run mypy < /dev/null`, and put its last line in your report.
- Push `op/b3-stage-mypy-2` with `git push origin op/b3-stage-mypy-2`. Then run `uv run python scripts/b2/ci_wait.py op/b3-stage-mypy-2 <full tip SHA> --worktree <your worktree> < /dev/null` in the background.

## Report

- The last line of full mypy.
- The fast check's diff line, and the `semantic` source and test counts it reports, if any.
- The four counts: fast check exit 3s, denied calls, fix rounds and `git merge b3` commits.

size estimate: 8 changed lines.

## Budget and ratio

- **`semantic` source:** Keep the source line count the same, with a line-for-line change in `tools.py`. Its budget is `(11858, 3450)`, and its tests are warn-only.
- **Ratio:** The fast check's 1.2 test ratio applies when a branch adds source lines. A one-line source fix with three changed test lines would fail it. Keep the test change as small as the fix allows. If the ratio still fails and it is the only FAIL, do not pad or cut anything. Commit, push, run `ci_wait.py`, and report the counts. The lead takes them to olliz.

## Rulings already made

- **The lead's rulings at 21:37Z:** These came after the builder's return at `c1c8fc1f`.
  - **Ratio waiver:** This branch adds 5 test lines for 1 source line. The rename touches 2 lines, and ruff format splits the typed `held` line into 3. The lead waives the 1.2 ratio for this branch only, at 5/1, because the fix is type-only and adds no test. The run is accepted when its only failure is the checks job's `test ratio` line and every test shard is green, as under the 19:12Z waiver method. The `b3` push run of the merge may be red on that line only, and a fully green docs push follows.
  - **The noqa:** The tuple concatenation in `tools.py` fails ruff RUF005. The form RUF005 asks for is the one full mypy rejects. A `# noqa: RUF005` with its reason on that line is accepted. The ban is on `type: ignore`.

- **Type-only:** No `type: ignore`, no `cast` to `Any`, and no change to what any test checks.
- **No new test:** Full mypy in the stage mypy job is the check for this branch.
- **Merging b3:** Do not `git merge b3` unless the lead asks. If it does, its message names the `ci_wait.py` option to use. `git fetch` is denied, so a merge always uses the local ref.

## Key requirements

- **Keep the plan current:** Only the lead edits the plan, `docs/plans/b3-plan.md`, so never edit it. If the work needs more or less than this brief says, stop and say so in your report, because that changes the scope.
- **Keep the implementation simple and in scope:** This brief is the whole scope. Write the least code that meets its acceptance rules. Give each acceptance rule one test, and put the edge cases of one rule in one table-driven test. Add no option, flag, setting or process code this brief does not name.

## Hard limits

- **Offline only:** No live calls, paid calls, deploys, grants, Genie use, warehouse use, AI Gateway calls, Codex calls or Aura resets.
- **Secrets:** Never read or name `.env`, `.envrc`, `~/.databrickscfg`, `$PHARMA_SECRETS_DIR` or `~/.config/semantic-pharma`.
- **Tests:** No Docker tests, because the full suite runs in CI. Keep the load light, and run only the test file named above.
- **B2 and MAIN:** Never write to, commit in, or run git or tmux against the B2 tree, the main checkout, `main`, `b2`, `b2-start` or the B2 sessions. Never read B2's sealed folder, question files, answer keys or run records, the B3 sealed area, or `semantic-pharma-b3-scratch/`.
- **Data:** Never write under `data/`.
- **Git:** Never write under `.git/info`, change shared git config or start a git gc. Never force-push, and push only `op/b3-stage-mypy-2`. Stage by path.
- **Warehouse:** `1ad956697a680c71` is never touched.
- **Guard:** The guard refuses a bare `eval` path argument, so use a full path. A denied command is a finding. Report it, and do not retry it another way.

## No stalls

- End every script or long command with `< /dev/null`. A stray prompt then gets end of input and exits.
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 900 uv run pytest tests/pharma_eval < /dev/null`. Exit code 124 means the run timed out. Report it.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- Run and probe scripts write one line per step to a log file in scratch. If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Poll GitHub at most once every 60 seconds. `ci_wait.py` already does.
