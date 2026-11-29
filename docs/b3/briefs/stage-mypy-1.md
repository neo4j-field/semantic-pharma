# Brief: stage-mypy-1

Branch `op/b3-stage-mypy-1`. Track: Stages, a Stage mypy fix. The lead wrote this brief at 2026-11-29T19:02Z. The full run 46298313766 on `b3` at `d4ab122f` was red only in the Stage mypy job. No other code merges until this branch does.

## Goal

Full mypy is clean on `b3` again. The Stage mypy log gave one error:

```
tests/pharma_eval/test_context.py:122: error: Dict entry 0 has incompatible type "str": "dict[str, list[dict[str, str]]]"; expected "str": "str"  [dict-item]
Found 1 error in 1 file (checked 370 source files)
```

At line 121, mypy infers `TWO_PARTS` as `dict[str, dict[str, str]]` from its first value. The `|=` on line 122 then adds a value of another type.

## Acceptance rules

1. **mypy is clean:** `uv run mypy < /dev/null` ends with `Success: no issues found`. Fix the error with a type annotation on `TWO_PARTS`, such as `dict[str, Any]`, and change no test's behavior. Do not use a `# type: ignore`.
2. **The tests still pass:** `test_metadata_precision` and the rest of `tests/pharma_eval/test_context.py` pass unchanged. This is a type-only fix, so it adds no test.

## Paths

```paths
tests/pharma_eval/test_context.py
```

## Docs

None.

## Checks

- `timeout 600 uv run pytest tests/pharma_eval/test_context.py < /dev/null`.
- The fast check, `uv run python scripts/b2/fast_checks.py < /dev/null`, must say CLEAN. Exit 3 means no slot came free, so run it again.
- After the fast check, run `timeout 900 uv run mypy < /dev/null` and put its last line in your report. The reviewer checks that line.
- Push `op/b3-stage-mypy-1` with `git push origin op/b3-stage-mypy-1`. Then run `uv run python scripts/b2/ci_wait.py op/b3-stage-mypy-1 <full tip SHA> --worktree <your worktree> < /dev/null` in the background.

size estimate: 2 changed lines.

## Rulings already made

- **Type-only fix:** Annotate the constant. Do not restructure the test or its data.
- **Merging b3:** Do not `git merge b3` unless the lead asks. `git fetch` is denied, so a merge always uses the local ref: `git merge b3`.

## Key requirements

- **Keep the plan current:** Only the lead edits the plan, `docs/plans/b3-plan.md`, so never edit it. If the work needs more or less than this brief says, stop and say so in your report, because that changes the scope.
- **Keep the implementation simple and in scope:** This brief is the whole scope. Write the least code that meets its acceptance rules. Give each acceptance rule one test, and put the edge cases of one rule in one table-driven test. Add no option, flag, setting or process code this brief does not name.

## Hard limits

- **Offline only:** No live calls, paid calls, deploys, grants, Genie use, warehouse use, AI Gateway calls, Codex calls or Aura resets.
- **Secrets:** Never read or name `.env`, `.envrc`, `~/.databrickscfg`, `$PHARMA_SECRETS_DIR` or `~/.config/semantic-pharma`.
- **Tests:** No Docker tests, because the full suite runs in CI. Keep the load light, and run only the test file named above.
- **B2 and MAIN:** Never write to, commit in, or run git or tmux against the B2 tree, the main checkout, `main`, `b2`, `b2-start` or the B2 sessions. Never read B2's sealed folder, question files, answer keys or run records, the B3 sealed area, or `semantic-pharma-b3-scratch/`.
- **Data:** Never write under `data/`.
- **Git:** Never write under `.git/info`, change shared git config or start a git gc. Never force-push, and push only `op/b3-stage-mypy-1`. Stage by path.
- **Warehouse:** `1ad956697a680c71` is never touched.
- **Guard:** The guard refuses a bare `eval` path argument, and a `git grep` whose pattern holds `eval`, so use full paths. A denied command is a finding. Report it, and do not retry it another way.

## No stalls

- End every script or long command with `< /dev/null`. A stray prompt then gets end of input and exits.
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 900 uv run pytest tests/pharma_eval < /dev/null`. Exit code 124 means the run timed out. Report it.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- Run and probe scripts write one line per step to a log file in scratch. If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Poll GitHub at most once every 60 seconds. `ci_wait.py` already does.
