# Brief: r-mypy-fix

**Track:** R, the Stage mypy fix. **Branch:** `wp/r-mypy-fix`. **Written:** 2026-11-29T00:54:46Z by the lead.

## Goal

The stage O7 push, b2 cc2b36f, is red only on Stage mypy, in CI run 46207434357. No other code merges until this is fixed. These are the 6 errors:

```text
src/pharma_eval/scoring/auditor.py:338: error: Incompatible types in assignment (expression has type "frozenset[str]", variable has type "tuple[Any | None, Any | None]")  [assignment]
src/pharma_eval/scoring/auditor.py:339: error: Argument "names" to "replace" of "SemanticFence" has incompatible type "tuple[Any | None, Any | None]"; expected "frozenset[str]"  [arg-type]
src/pharma_eval/scoring/report.py:541: error: Incompatible types in assignment (expression has type "list[RunRecord]", variable has type "Path")  [assignment]
src/pharma_eval/scoring/report.py:543: error: "Path" has no attribute "__iter__" (not iterable)  [attr-defined]
src/pharma_eval/scoring/report.py:549: error: "Path" has no attribute "__iter__" (not iterable)  [attr-defined]
src/pharma_eval/scoring/report.py:549: error: Argument 1 to "len" has incompatible type "Path"; expected "Sized"  [arg-type]
```

## Acceptance rules

1. Fix these errors with the least change, keeping behavior. In each file one name is reused for two types. Give the second use its own name.
2. `timeout 900 uv run mypy < /dev/null` ends `Success: no issues found`. Put that last line in the report.
3. No test changes are needed, because behavior does not change. The existing tests must still pass.
4. The eval source line count must not rise.

## Paths

```paths
src/pharma_eval/scoring/auditor.py
src/pharma_eval/scoring/report.py
```

## Docs to update

None.

## Checks

- `uv run python scripts/b2/fast_checks.py < /dev/null` until it ends with `CLEAN`. Exit 3 means no slot came free, so run it again.
- `timeout 900 uv run mypy < /dev/null`, after the fast check.
- `timeout 600 uv run pytest tests/pharma_eval/scoring < /dev/null`.
- Push `wp/r-mypy-fix` and run `uv run python scripts/b2/ci_wait.py wp/r-mypy-fix <full 40-hex sha> --worktree <your full worktree path> < /dev/null` in the background. It must exit 0.

size estimate: 12 changed lines

## Rulings already made

- **Own branch:** The fix was first given to `r-extract-sample`, but that branch cannot meet its line budgets within its size, so the lead split the fix out at 00:54:46Z to unblock `b2`.
- **Never:** Never read or name `.env`, `.envrc`, `~/.databrickscfg`, `$PHARMA_SECRETS_DIR` or `~/.config/semantic-pharma`. Never read the sealed area or `runs-local/`. Builders cannot remove untracked files, so make no probe files. Do not merge b2 until the lead asks.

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
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 600 uv run pytest tests/pharma_eval/scoring < /dev/null`. Exit code 124 means the run timed out. Report it.
- The full suite runs only in CI. Run only the test files you change locally.
- `ci_wait.py` has its own deadline. Run it in the background with no `timeout`.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Do not end your turn while a fast check or `ci_wait.py` you started is still running. Wait for its notice, then send the final report.
