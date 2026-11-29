# Brief: stage-mypy-o2

Branch `op/b3-stage-mypy-o2`. Track: Stage mypy fix, from the O2 stage-end full run 46275733405 on `b3` at `668d082a`.

## Goal

The O2 stage-end full run is red only in its Stage mypy job, with one error:

```
src/pharma_eval/scoring/report.py:342: error: Cannot determine type of "g"  [has-type]
Found 1 error in 1 file (checked 366 source files)
```

Line 342 binds `g` with a walrus inside a list comprehension:
`body = [[n, (g := gaps[n][tagged]).size, _ci(g), *_wtl(g)] for n in h1_names]`.
Make full mypy pass on the whole tree, with no change to what the report prints.

## Acceptance rules

1. **Full mypy passes:** `uv run mypy < /dev/null` ends with `Success: no issues found in <n> source files`.
2. **Same report:** the Table 3 rows come out exactly as before. The existing report tests in `tests/pharma_eval/` already cover Table 3 and must pass unchanged. Add no test, because this is a type fix that changes no behavior.

## Paths

```paths
src/pharma_eval/scoring/report.py
```

No docs.

## Checks

- Run the report tests by file, for example `timeout 600 uv run pytest tests/pharma_eval/test_scores_report.py < /dev/null`. If another test file covers Table 3, run that one by file too.
- The fast check, `uv run python scripts/b2/fast_checks.py < /dev/null`, must say CLEAN.
- After the fast check, run full mypy with `timeout 900 uv run mypy < /dev/null`, and put its last line in the report.
- Push `op/b3-stage-mypy-o2`, then run `uv run python scripts/b2/ci_wait.py op/b3-stage-mypy-o2 <full tip SHA> --worktree <your worktree> < /dev/null` in the background. CI must be fully green. Wait for its completion notice before you read its output.

size estimate: 6 changed lines.

## Rulings already made

- **The fix:** do the least change that gives mypy a known type for `g`. For example, compute the masked gaps per name first, in a dict or a small loop, then build `body` from it. Do not add a `type: ignore` and do not change the mypy config.
- **Line budget:** package `eval` is over its pinned budget, so this branch must be net zero or less there. If the fix adds a line, pay for it with a behavior-preserving cut in `report.py`, and list each cut in your report. Do not pack lines (no joined statements, no lost names) to save lines. If you cannot reach CLEAN without changing behavior, stop and report.
- **Size stop line:** stop and report only if the diff passes 400 changed lines.
- Do not `git merge b3` unless the lead asks. If the lead asks, its message names the `ci_wait.py` option to use.

## Key requirements

- **Keep the plan current:** Only the lead edits the plan, `docs/plans/b3-plan.md`, so never edit it. If the work needs more or less than this brief says, stop and say so in your report, because that changes the scope.
- **Keep the implementation simple and in scope:** This brief is the whole scope. Write the least code that meets its acceptance rules. Give each acceptance rule one test, and put the edge cases of one rule in one table-driven test. Add no option, flag, setting or process code this brief does not name.

## Hard limits while B2 runs

- **Offline only:** no live calls, paid calls, deploys, grants, Genie use, warehouse use, AI Gateway calls, Codex calls or Aura resets.
- **Secrets:** never read or name `.env`, `.envrc`, `~/.databrickscfg`, `$PHARMA_SECRETS_DIR` or `~/.config/semantic-pharma`.
- **Tests:** no Docker tests, because the full suite runs in CI. Keep the load light: run only your own tests, by file or node id.
- **B2:** never write to, commit in, or run git or tmux against the B2 tree, `b2`, `b2-start` or the B2 sessions. Never read B2's sealed folder, question files or answer keys, or the B3 sealed area.
- **Data:** never write under `data/`.
- **Git:** never write under `.git/info`, change shared git config or start a git gc. Never force-push, and push only `op/b3-stage-mypy-o2`.
- **Warehouse:** `1ad956697a680c71` is never touched.
- **Guard:** the guard refuses a bare `eval` path argument, so use `eval/config` or a full path. A denied command is a finding: report it and do not retry it another way.

## No stalls

- End every script or long command with `< /dev/null`. A stray prompt then gets end of input and exits.
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 900 uv run pytest tests/pharma_eval < /dev/null`. Exit code 124 means the run timed out. Report it.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- Run and probe scripts write one line per step to a log file in scratch. If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Poll GitHub at most once every 60 seconds. `ci_wait.py` already does.
