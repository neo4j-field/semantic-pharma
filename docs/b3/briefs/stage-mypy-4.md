# Brief: stage-mypy-4

Branch `op/b3-stage-mypy-4`. Track: Stages, the Stage mypy fix. The lead wrote this brief at 2026-11-30T16:27Z. The O6 stage-end full run, 46461516572 on `3604bd71`, is red only in its Stage mypy job, and every test shard is green. By the Stage mypy rule, this fix merges before any other code.

## Goal

Full mypy finds 3 errors in 2 files. They came in with `extract-check`, which is merged, so the fold rule cannot put the fix on that branch. The fast check runs strict mypy only on the kit folders, so it did not see them. This branch fixes all 3 errors and changes no behavior.

The CI log, word for word:

```
src/pharma_eval/scoring/cli.py:125: error: Incompatible types in assignment (expression has type "list[dict[str, int | float | str | date | list[str | int | float | date] | None]]", target has type "str")  [assignment]
src/pharma_eval/scoring/cli.py:129: error: Argument 1 to "append" of "list" has incompatible type "dict[str, str]"; expected "dict[str, object]"  [arg-type]
tests/pharma_eval/test_scoring_cli.py:251: error: List comprehension has incompatible type List[dict[str, Sequence[Collection[str]] | str]]; expected List[dict[str, str]]  [misc]
Found 3 errors in 2 files (checked 374 source files)
```

## Acceptance rules

1. **Full mypy is clean:** `timeout 900 uv run mypy < /dev/null` ends with `Success: no issues found`.
   - **`cli.py`:** The check sheet `row` in the `check-sheet` command is inferred as `dict[str, str]`. Declare it with the type the `rows` list holds, so the `facts` list and the `append` both type-check. The rows written stay the same.
   - **`test_scoring_cli.py`:** Give `want` a type that holds both the item string and the `facts` list, or build it in one step. The rows and what the test checks stay the same.
   - Do not add `type: ignore`, and do not `cast` to `Any`.
2. **No behavior change:** No test changes what it checks. This branch adds no new test. The fix is type-only.

## Paths

```paths
src/pharma_eval/scoring/cli.py
tests/pharma_eval/test_scoring_cli.py
```

Touch no other file. If full mypy names a file outside these two, stop and report it.

## Checks

- `timeout 900 uv run pytest tests/pharma_eval/test_scoring_cli.py < /dev/null`.
- The fast check, `uv run python scripts/b2/fast_checks.py < /dev/null`, must say CLEAN. Exit 3 means no slot came free, so run it again.
- Then run `timeout 900 uv run mypy < /dev/null`, and put its last line in your report.
- Push `op/b3-stage-mypy-4` with `git push origin op/b3-stage-mypy-4`. Then run `uv run python scripts/b2/ci_wait.py op/b3-stage-mypy-4 <full tip SHA> --worktree <your worktree> < /dev/null` in the background.

## Report

- The base SHA and the tip SHA.
- The last line of full mypy.
- The fast check's diff line.
- The four counts: fast check exit 3s, denied calls, fix rounds and `git merge b3` commits.

size estimate: 10 changed lines.

## Ratio

- **If the only FAIL is the 1.2 test ratio:** Do not pad, pack or cut anything to pass it. Commit, push, run `ci_wait.py`, and report the counts and its exit code. A type fix in a test can trip the ratio, and the lead waives it for this branch by the `stage-mypy-2` method.

## Rulings already made

- **Type-only:** No `type: ignore`, no `cast` to `Any`, and no change to what any test checks.
- **No new test:** Full mypy in the stage mypy job is the check for this branch.
- **Fold rule:** A small follow-up, such as a type fix, folds into the branch that caused it. Any further type or ratio fix this branch needs goes on this branch, not a new one.
- **Merging b3:** Do not `git merge b3` unless the lead asks. If it does, its message names the `ci_wait.py` option to use. `git fetch` is denied, so a merge always uses the local `b3` ref.

## Key requirements

- **Keep the plan current:** Only the lead edits the plan, `docs/plans/b3-plan.md`, so never edit it. If the work needs more or less than this brief says, stop and say so in your report, because that changes the scope.
- **Keep the implementation simple and in scope:** This brief is the whole scope. Write the least code that meets its acceptance rules. Give each acceptance rule one test, and put the edge cases of one rule in one table-driven test. Add no option, flag, setting or process code this brief does not name.

## Hard limits

- **Offline only:** No live calls, paid calls, deploys, grants, Genie use, warehouse use, AI Gateway calls, Anthropic API calls, Codex calls or Aura resets.
- **Secrets:** Never read or name `.env`, `.envrc`, `~/.databrickscfg`, `$PHARMA_SECRETS_DIR` or `~/.config/semantic-pharma`.
- **Tests:** No Docker tests, because the full suite runs in CI. Keep the load light, and run only the test file named above.
- **B2 and MAIN:** Never write to, commit in, or run git or tmux against the B2 tree, the main checkout, `main`, `b2`, `b2-start` or the B2 sessions. Never read B2's sealed folder, question files, answer keys or run records, the B3 sealed area, or `semantic-pharma-b3-scratch/`.
- **Data:** Never write under `data/`.
- **Git:** Never write under `.git/info`, change shared git config or start a git gc. Never force-push, and push only `op/b3-stage-mypy-4`. Stage by path.
- **Warehouse:** `1ad956697a680c71` is never touched.
- **Guard:** The guard refuses a bare `eval` path argument and a `git grep` whose text holds the word `eval`, so use full paths. A denied command is a finding. Report it, and do not retry it another way. A narrower or plainer form of the same command counts as a retry.

## No stalls

- End every script or long command with `< /dev/null`. A stray prompt then gets end of input and exits.
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 900 uv run pytest tests/pharma_eval < /dev/null`. Exit code 124 means the run timed out. Report it.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- Run and probe scripts write one line per step to a log file in scratch. If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Poll GitHub at most once every 60 seconds. `ci_wait.py` already does.
