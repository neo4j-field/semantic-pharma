# Brief: genie-error-sql

Branch `op/b3-genie-error-sql`. Track: Phase 3, backlog item 11 in `docs/b3/backlog.md`: "Genie error envelope keeps `meta.sql` when the result fetch fails".

## Goal

`GenieAdapter.ask` in `src/pharma_eval/agent/genie.py` takes each query attachment's SQL from the finished Genie message, then fetches its result with `client.get_query_result`. If that fetch raises `GenieError`, the error goes up through `handler` as a `ToolError`. `ToolRegistry._run` then turns it into `ToolResult(result=None, error=...)` with an empty `meta`. So the SQL Genie reported is lost: `runner.executed_statements` reads `meta.sql` from the envelope and finds nothing, and the run record holds no Genie statement for that call. The B2 step notes name this gap (C-8 pre-tag checks, "Gap"). The envelope should keep the SQL.

## Acceptance rules

1. **Failed fetch keeps the SQL:** when Genie's message completes with a query attachment and `get_query_result` raises `GenieError`, `genie_ask` returns an error envelope:
   - its `error` is the same text the model saw before;
   - its `meta.platform` is Databricks;
   - its `meta.sql` holds that query's SQL as a failed statement: `error` set to the same text, `rows_returned` None, with the run's principal and the start time, as `StatementStamp.failed` gives it.
   Any query fetched without error before the failure stays in `meta.sql` as an ok statement, in order, ahead of the failed one. Use the existing `FakeGenieClient` seam in `tests/pharma_eval/test_tools.py`, with a fetch that raises. That is the recorded fixture; no live call. One table test: one query whose fetch fails, and two queries where the second fetch fails.
2. **The record keeps it:** `runner.executed_statements` on a run whose `genie_ask` call holds that envelope gives an `ExecutedStatement` with `source` `genie`, the SQL and the error. Test it in the same test as rule 1, or as one row of the existing runner tests, whichever adds fewer lines.
3. **Unchanged:** a successful ask, a Genie timeout and a FAILED message keep their current results. The existing tests in `test_tools.py` pass unchanged. An `InfraError` from the fetch still ends the run, as now.

## Paths

```paths
src/pharma_eval/agent/genie.py
```

Tests go in `tests/pharma_eval/`. Docs: the `genie.py` module docstring, one clause saying a failed result fetch keeps the SQL in `meta.sql`. No other doc.

## Checks

- Run only the test files you touch, by file. For example: `timeout 600 uv run pytest tests/pharma_eval/test_tools.py < /dev/null`.
- The fast check, `uv run python scripts/b2/fast_checks.py < /dev/null`, must say CLEAN.
- Then run `uv run mypy` on each test file you touch, for example `uv run mypy tests/pharma_eval/test_tools.py < /dev/null`. Put its last line in the report. The fast check's mypy does not cover `tests/`.
- Push `op/b3-genie-error-sql`, then run `uv run python scripts/b2/ci_wait.py op/b3-genie-error-sql <full tip SHA> --worktree <your worktree> < /dev/null` in the background. CI must be fully green.

size estimate: 60 changed lines, counting the cuts.

## Rulings already made

- **Where:** the fix lives in `ask`. On a `GenieError` from `get_query_result`, `ask` returns the error `ToolResult` itself, with `meta=ToolMeta(platform=Platform.DATABRICKS, sql=...)`, in place of raising. `handler` keeps its `except GenieError` for the other errors. No change to `registry.py`, `ToolError` or the tool contract.
- **Stop at the first failed fetch:** queries after the failed one are not fetched and not recorded. Genie gives one query attachment in the B2 records, so this is a known limit, not a case to handle.
- **The model sees the same text:** the envelope's `error` string is the `GenieError` text it would have seen before.
- **Line budget:** package `eval` is over its pinned budget, so this branch must be net zero or less there. Pay for the new lines with behavior-preserving cuts in the files you touch, and list each cut in your report, with its file and what it was. Do not pack lines (no joined statements, no lost names) to save lines. If you cannot reach CLEAN without changing behavior, stop and report.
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
- **Git:** never write under `.git/info`, change shared git config or start a git gc. Never force-push, and push only `op/b3-genie-error-sql`.
- **Warehouse:** `1ad956697a680c71` is never touched.
- **Guard:** the guard refuses a bare `eval` path argument, so use `eval/config` or a full path. A denied command is a finding: report it and do not retry it another way.

## No stalls

- End every script or long command with `< /dev/null`. A stray prompt then gets end of input and exits.
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 900 uv run pytest tests/pharma_eval < /dev/null`. Exit code 124 means the run timed out. Report it.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- Run and probe scripts write one line per step to a log file in scratch. If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Poll GitHub at most once every 60 seconds. `ci_wait.py` already does.
