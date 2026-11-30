# Brief: stage-mypy-3

Branch `op/b3-stage-mypy-3`. Track: Stages, the Stage mypy fix. The lead wrote this brief at 2026-11-30T01:34Z. The O5 stage-end full run, 46335265826 on `3305abb7`, is red only in its Stage mypy job, and every test shard is green. By the Stage mypy rule, this fix merges before any other code.

## Goal

Full mypy finds 24 errors in 3 files. They came in with `direct-api` and `b3-families`. The fast check runs strict mypy only on the kit folders, so it did not see them. This branch fixes all 24 errors and changes no behavior.

The CI log shows only the first lines. Run `timeout 900 uv run mypy < /dev/null` first to get the full list. The lines the log shows, word for word:

```
src/pharma_eval/agent/llm.py:167: error: Argument 1 to "Client" has incompatible type "**dict[str, BaseTransport]"; expected "int"  [arg-type]
src/pharma_eval/agent/llm.py:167: error: Argument 1 to "Client" has incompatible type "**dict[str, BaseTransport]"; expected "Mapping[str, list[Callable[..., Any]]] | None"  [arg-type]
src/pharma_eval/agent/llm.py:167: error: Argument 1 to "Client" has incompatible type "**dict[str, BaseTransport]"; expected "URL | str"  [arg-type]
src/pharma_eval/agent/llm.py:167: error: Argument 1 to "Client" has incompatible type "**dict[str, BaseTransport]"; expected "str | Callable[[bytes], str | None]"  [arg-type]
src/pharma_eval/agent/cli_check.py:31: error: Argument 4 to "for_gateway" of "AnthropicMessagesClient" has incompatible type "**dict[str, str]"; expected "int"  [arg-type]
src/pharma_eval/agent/cli_check.py:31: error: Argument 4 to "for_gateway" of "AnthropicMessagesClient" has incompatible type "**dict[str, str]"; expected "bool"  [arg-type]
src/pharma_eval/agent/cli_check.py:31: error: Argument 4 to "for_gateway" of "AnthropicMessagesClient" has incompatible type "**dict[str, str]"; expected "BaseTransport | None"  [arg-type]
src/pharma_eval/agent/cli_check.py:35: error: Argument 3 to "for_anthropic" of "AnthropicMessagesClient" has incompatible type "**dict[str, str]"; expected "BaseTransport | None"  [arg-type]
tests/pharma_eval/test_b3_families.py:49: error: List item 0 has incompatible type "tuple[dict[str, list[list[int]]], dict[str, list[list[int]]], str, str]"; expected "tuple[dict[str, list[list[int]]], None, str, str]"  [list-item]
tests/pharma_eval/test_b3_families.py:58: error: Argument 1 to "mean" has incompatible type "Sequence[Sequence[object]]"; expected "..."  [arg-type]
tests/pharma_eval/test_b3_families.py:58: error: Unsupported operand types for - ("ndarray[tuple[Any, ...], dtype[float64]]" and "ndarray[tuple[Any, ...], dtype[float64]]")  [operator]
tests/pharma_eval/test_b3_families.py:63: error: Argument 1 to "mean" has incompatible type "Sequence[Sequence[object]]"; expected "..."  [arg-type]
tests/pharma_eval/test_b3_families.py:98: error: Argument 1 to "_rows" has incompatible type "dict[str, list[object]]"; expected "Mapping[str, Sequence[Sequence[object]]]"  [arg-type]
Found 24 errors in 3 files (checked 374 source files)
```

## Acceptance rules

1. **Full mypy is clean:** `uv run mypy < /dev/null` ends with `Success: no issues found`.
   - **`llm.py` and `cli_check.py`:** These errors come from `**` unpacking of an untyped dict into a call. Pass the arguments by name, or with a typed conditional, so the call is the same at run time. The same client is built, with the same transport, base URL and headers.
   - **`test_b3_families.py`:** Give the table rows and helper inputs types that match the values they hold, such as a declared row type or a wider parameter type. The rows, the values and what each test checks stay the same.
   - Do not add `type: ignore`, and do not `cast` to `Any`.
2. **No behavior change:** No test changes what it checks. Every existing test passes unchanged in meaning, so this branch adds no new test. The fix is type-only.

## Paths

```paths
src/pharma_eval/agent/llm.py
src/pharma_eval/agent/cli_check.py
tests/pharma_eval/test_b3_families.py
```

Touch no other file. If full mypy names a file outside these three, stop and report it.

## Checks

- `timeout 900 uv run pytest tests/pharma_eval/test_direct_api.py tests/pharma_eval/test_b3_families.py < /dev/null`.
- The fast check, `uv run python scripts/b2/fast_checks.py < /dev/null`, must say CLEAN. Exit 3 means no slot came free, so run it again.
- Then run `timeout 900 uv run mypy < /dev/null`, and put its last line in your report.
- Push `op/b3-stage-mypy-3` with `git push origin op/b3-stage-mypy-3`. Then run `uv run python scripts/b2/ci_wait.py op/b3-stage-mypy-3 <full tip SHA> --worktree <your worktree> < /dev/null` in the background.

## Report

- The last line of full mypy.
- The fast check's diff line, and the `eval` source and test counts it reports.
- The four counts: fast check exit 3s, denied calls, fix rounds and `git merge b3` commits.

size estimate: 30 changed lines.

## Budget and ratio

- **`eval` budget:** It is `(8780, 8217)`. Keep `eval` source at the same line count or fewer, with line-for-line changes where you can.
- **If the only FAIL is the budget or the 1.2 test ratio:** Do not pad, pack or cut anything to pass it. Commit, push, run `ci_wait.py`, and report the counts. The lead takes them to olliz.

## Rulings already made

- **The lead's call, 01:34Z:** This branch starts after the 01:00Z cutoff for new builders. The Stage mypy rule requires a green stage-end run before the stage file, and the fix is type-only.
- **Type-only:** No `type: ignore`, no `cast` to `Any`, and no change to what any test checks.
- **No new test:** Full mypy in the stage mypy job is the check for this branch.
- **Merging b3:** Do not `git merge b3` unless the lead asks. If it does, its message names the `ci_wait.py` option to use. `git fetch` is denied, so a merge always uses the local `b3` ref.

## Key requirements

- **Keep the plan current:** Only the lead edits the plan, `docs/plans/b3-plan.md`, so never edit it. If the work needs more or less than this brief says, stop and say so in your report, because that changes the scope.
- **Keep the implementation simple and in scope:** This brief is the whole scope. Write the least code that meets its acceptance rules. Give each acceptance rule one test, and put the edge cases of one rule in one table-driven test. Add no option, flag, setting or process code this brief does not name.

## Hard limits

- **Offline only:** No live calls, paid calls, deploys, grants, Genie use, warehouse use, AI Gateway calls, Anthropic API calls, Codex calls or Aura resets.
- **Secrets:** Never read or name `.env`, `.envrc`, `~/.databrickscfg`, `$PHARMA_SECRETS_DIR` or `~/.config/semantic-pharma`.
- **Tests:** No Docker tests, because the full suite runs in CI. Keep the load light, and run only the test files named above.
- **B2 and MAIN:** Never write to, commit in, or run git or tmux against the B2 tree, the main checkout, `main`, `b2`, `b2-start` or the B2 sessions. Never read B2's sealed folder, question files, answer keys or run records, the B3 sealed area, or `semantic-pharma-b3-scratch/`.
- **Data:** Never write under `data/`.
- **Git:** Never write under `.git/info`, change shared git config or start a git gc. Never force-push, and push only `op/b3-stage-mypy-3`. Stage by path.
- **Warehouse:** `1ad956697a680c71` is never touched.
- **Guard:** The guard refuses a bare `eval` path argument, so use a full path. A denied command is a finding. Report it, and do not retry it another way.

## No stalls

- End every script or long command with `< /dev/null`. A stray prompt then gets end of input and exits.
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 900 uv run pytest tests/pharma_eval < /dev/null`. Exit code 124 means the run timed out. Report it.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- Run and probe scripts write one line per step to a log file in scratch. If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Poll GitHub at most once every 60 seconds. `ci_wait.py` already does.
