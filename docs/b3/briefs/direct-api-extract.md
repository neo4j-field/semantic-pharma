# Brief: direct-api-extract

Branch `op/b3-direct-api-extract`. Track: O6, the last item, and point 1 of the plan section "Next session, first item: the direct Anthropic API". The lead wrote this brief at 2026-11-30T15:28Z. The merge base is the `b3` tip the builder starts from, and the builder reports it.

The user gave the go at about 2026-11-29T23:49Z on reversing the 2026-11-24 gateway decision, for offline code only. `direct-api` is merged: the runner and its preflight build their client from `harness.llm.route` through `model_client` in `src/pharma_eval/agent/cli_check.py`. The scoring extractor still builds its client through the gateway only, in `_messages_client` in `src/pharma_eval/scoring/cli.py`. Read the plan section's point 1, `docs/b3/briefs/direct-api.md`, `model_client` and `_messages_client` first.

## Goal

The scoring extractor follows the same `llm.route` switch as the runner, so the bill does not split across two vendors. The gateway stays the default and its path does not change.

## Acceptance rules

1. **The switch:** `_messages_client` builds its client through `model_client`, with the harness `max_tokens`. On the `gateway` route the client is built exactly as today, with `llm.endpoint`. On the `anthropic` route it is the direct client with the harness `model`. No second copy of the route `match` is written.
2. **The model column:** The `model` that `cmd_extract` writes on each extract row is the name the client sent on its route: `llm.endpoint` on the gateway and the harness `model` on the anthropic route.
3. **Offline fence, a MUST:** No test can make a paid call or reach a live gateway on either route. `tests/conftest.py` patches `Gateway` in `scoring/cli.py` today. If the scoring CLI no longer looks `Gateway` up there, move or add that patch where the lookup now happens, so the gateway row still raises `LiveClientInTests`. The `httpx` transport patch already fences the direct client.
4. **Help and docstrings:** The scoring CLI's module docstring and the `extract` help text no longer say the extractor always calls the AI Gateway. They name the route `harness.yaml` chooses.

## Tests

- Rules 1 to 3: one table-driven test in `tests/pharma_eval/test_scoring_cli.py` over both routes. Each row builds the extractor's client with no fixture transport. The gateway row checks the gateway path is the one called, with `llm.endpoint`, and raises `LiveClientInTests`. The anthropic row checks the direct client has the harness `model` and raises `LiveClientInTests` on its first request. Add a row or an assertion for rule 2's model column, through the existing extract test's fake client if that is shorter.
- Rule 4 needs no test.
- Extend an existing test where one already covers the code. Change no other test.

## Paths

```paths
src/pharma_eval/scoring/cli.py
src/pharma_eval/agent/cli_check.py
tests/conftest.py
tests/pharma_eval/test_scoring_cli.py
docs/evaluation.md
docs/pipeline.md
docs/architecture.md
```

The lead added `docs/pipeline.md` and `docs/architecture.md` at 16:14Z for the nit pass only. Their lines that say the extractor always goes through the AI Gateway, or uses no Anthropic API key, must name the route instead.

Touch no other file. Touch `cli_check.py` only if the import contracts refuse `scoring` importing it. Then move `model_client` to `src/pharma_eval/agent/llm.py`, say so, and stop to ask the lead to add that path. In `docs/evaluation.md`, extend the `route` paragraph `direct-api` added: the extractor follows the same setting.

## Checks

- Run only the test files you touch, for example `timeout 900 uv run pytest tests/pharma_eval/test_scoring_cli.py tests/pharma_eval/test_direct_api.py < /dev/null`.
- The fast check, `uv run python scripts/b2/fast_checks.py < /dev/null`, must say CLEAN. Exit 3 means no slot came free, so run it again.
- Push `op/b3-direct-api-extract` with `git push origin op/b3-direct-api-extract`. Then run `uv run python scripts/b2/ci_wait.py op/b3-direct-api-extract <full tip SHA> --worktree <your worktree> < /dev/null` in the background. CI must be fully green.

## Report

- The base SHA and the tip SHA.
- Whether `tests/conftest.py` needed a change, and why.
- Whether the import contracts accepted `scoring` importing `cli_check`.
- The four counts: fast check exit 3s, denied calls, fix rounds and `git merge b3` commits.

size estimate: 60 changed lines.

## Rulings already made

- **The user's go:** The reversal is the user's, typed in toq's session at about 2026-11-29T23:49Z. Offline code only.
- **SDK only:** Calls go through the `anthropic` SDK client, through the existing classmethods. No new client code, no hand-written HTTP and no retry loop. A new dependency is a hard limit: stop.
- **Gateway stays:** The gateway path stays callable and unchanged, and it stays the default. No `harness.yaml` changes.
- **Not here:** The API key, its secret handling, the guard, the settings, `.env` files, any live or paid call, the price tables, the platform cost script and any change to an arm's prompts, tools or model ids.
- **Size stop line:** Stop and report if the diff passes 400 changed lines.
- **Merging b3:** Do not `git merge b3` unless the lead asks. If it does, its message names the `ci_wait.py` option to use. `git fetch` is denied, so a merge always uses the local `b3` ref.

## Key requirements

- **Keep the plan current:** Only the lead edits the plan, `docs/plans/b3-plan.md`, so never edit it. If the work needs more or less than this brief says, stop and say so in your report, because that changes the scope.
- **Keep the implementation simple and in scope:** This brief is the whole scope. Write the least code that meets its acceptance rules. Give each acceptance rule one test, and put the edge cases of one rule in one table-driven test. Add no option, flag, setting or process code this brief does not name.

## Hard limits

- **Offline only:** No live calls, paid calls, deploys, grants, Genie use, warehouse use, AI Gateway calls, Anthropic API calls, Codex calls or Aura resets.
- **Secrets:** Never read or name `.env`, `.envrc`, `~/.databrickscfg`, `$PHARMA_SECRETS_DIR` or `~/.config/semantic-pharma`. Never read a real API key.
- **Tests:** No Docker tests, because the full suite runs in CI. Keep the load light, and run only your own test files.
- **B2 and MAIN:** Never write to, commit in, or run git or tmux against the B2 tree, the main checkout, `main`, `b2`, `b2-start` or the B2 sessions. Never read B2's sealed folder, question files, answer keys or run records, the B3 sealed area, or `semantic-pharma-b3-scratch/`.
- **Data:** Never write under `data/`.
- **Git:** Never write under `.git/info`, change shared git config or start a git gc. Never force-push, and push only `op/b3-direct-api-extract`. Stage by path.
- **Warehouse:** `1ad956697a680c71` is never touched.
- **Guard:** The guard refuses a bare `eval` path argument and a `git grep` whose text holds the word `eval`, so use full paths. A denied command is a finding. Report it, and do not retry it another way. A narrower or plainer form of the same command counts as a retry.

## No stalls

- End every script or long command with `< /dev/null`. A stray prompt then gets end of input and exits.
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 900 uv run pytest tests/pharma_eval < /dev/null`. Exit code 124 means the run timed out. Report it.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- Run and probe scripts write one line per step to a log file in scratch. If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Poll GitHub at most once every 60 seconds. `ci_wait.py` already does.
