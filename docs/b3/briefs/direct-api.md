# Brief: direct-api

Branch `op/b3-direct-api`. Track: the plan section "Next session, first item: the direct Anthropic API", started tonight by the user's 23:49Z decision. The lead wrote this brief at 2026-11-29T23:56Z. The builder starts before 01:00Z. If the branch is not green and reviewed by 02:00Z, it stays pushed on `op/b3-direct-api`, unmerged.

## Goal

The user gave the go at about 23:49Z on reversing the 2026-11-24 gateway decision, for offline code only. The B3 runner and its preflight can call the Anthropic API directly, through the `anthropic` SDK client, in place of the Databricks AI Gateway. One setting in the harness config chooses the route. The default stays the gateway, so every pinned config and arm runs exactly as before.

The API key, any guard or settings change, and any live or paid call are out of scope. They stay the user's.

## Acceptance rules

1. **The route setting:** `LLMSettings` in `src/pharma_eval/agent/config.py` gains `route`, which is `"gateway"` or `"anthropic"`, with `"gateway"` as the default. A harness file with no `route` loads as `"gateway"`. Any other value raises the config loader's existing error. No `harness.yaml` file changes.
   - **Test:** One table-driven test: no route, `gateway`, `anthropic`, and one bad value that raises.
2. **The direct client:** `AnthropicMessagesClient` gains one classmethod beside `for_gateway`, such as `for_anthropic`. It builds a plain `anthropic.Anthropic` client with the SDK's own retries and an optional `transport`, as `for_gateway` takes one. It hides `ANTHROPIC_CUSTOM_HEADERS` while it builds, as `Gateway.sdk_client` does, by reusing that helper. It passes no `api_key` and no `base_url`, so the SDK reads its key from the environment itself. No project code reads, names in a log, or checks the key's value. The client sends no Databricks request tags or headers.
   - **Test:** One test on a recorded fixture: an `httpx` mock transport replays a recorded Messages response. The test checks the request went to the SDK's default Anthropic host, that it carried no `ANTHROPIC_CUSTOM_HEADERS` header and no Databricks tag, and that the client returned the fixture's final message. The test sets the key variable to a fixed placeholder with `monkeypatch.setenv`. No test reads a real key from the environment or any file.
3. **The model name:** On the `anthropic` route, the request sends the harness `model`, such as `claude-sonnet-5-5`, not `llm.endpoint`. The records already carry the harness `model` on both routes, so the per-model report rows and the price lookup do not split. Confirm that in your report with the file and line where a record takes its model.
   - **Test:** Fold into rule 4's test: the request body's `model` is the harness `model`.
4. **The runner and the preflight:** `src/pharma_eval/agent/cli.py` and `src/pharma_eval/agent/cli_check.py` build the client from `harness.llm.route`. `gateway` calls `for_gateway` exactly as today. `anthropic` calls the new classmethod. The preflight on the `anthropic` route builds the client, so a missing key fails there with the SDK's own error, before any run.
   - **Test:** One table-driven test over both routes, on fixtures. The gateway row checks that the gateway path is still the one called, unchanged. The anthropic row checks the direct client is built with the harness `model`.
5. **Offline fence, a MUST:** No test can make a paid call. `tests/conftest.py` already patches `httpx2.HTTPTransport.handle_request` for every test. Show that this fence also stops the direct client.
   - **Test:** One test: a direct client built with no fixture transport raises `LiveClientInTests` on its first request. Change `tests/conftest.py` only if this test fails without a change, and say so.

## olliz's findings, folded in at 2026-11-30T00:05Z

olliz checked this brief at `58487384` against `anthropic` 2.13.0, offline, and found 2 MUSTs, 3 SHOULDs and 1 NIT. They are part of the rules above from here.

- **MUST 1, rule 2:** The SDK reads `ANTHROPIC_BASE_URL` and `ANTHROPIC_AUTH_TOKEN` from the environment while it builds. So the direct classmethod hides both, with the same `_env_hidden` helper as `ANTHROPIC_CUSTOM_HEADERS`. Rule 2's test sets decoy values for all three with `monkeypatch`. It checks that the request went to the default Anthropic host, with no `Authorization` header and no custom header.
- **MUST 2, rule 4:** With no key in the environment, `anthropic.Anthropic()` builds fine, and the SDK raises only at the first request. So on the `anthropic` route, the preflight stops before any run when the key is missing. It does so through an offline step that reaches the SDK's own auth check, such as a captured request preview, with no network and no read of the key's value. Rule 4's test adds a row with the key variable removed by `monkeypatch.delenv`, and it shows the preflight exits before a run.
- **SHOULD 1:** The direct classmethod keeps `for_gateway`'s `max_retries` default of 5 and the same timeout, so F1 behavior does not differ by route.
- **SHOULD 2:** Pre-registration L46 pins "the gateway settings" in the manifest. The builder confirms in the report that the manifest captures `llm.route`, through the harness hash or a field, and adds no code for it. The lead logs on the board the conditions for using the `anthropic` route in any scored run.
- **SHOULD 3:** The fixture is built from an existing recorded gateway Messages response body, which has the same wire format. The fixture file or the test docstring says so.
- **NIT:** If `_hint` or `_auth_failure` gives Databricks sign-in hints on a direct-route 401, the report notes it. It is not fixed here.

## Out of scope

- **Scoring extractor:** `src/pharma_eval/scoring/cli.py` builds the extract client through the gateway. That file is owned tonight by `op/b3-b3-families`. The extractor switch is a follow-up branch after that merge, and the lead logs it on the board. Do not touch that file.
- **Not here:** The API key, its secret handling, the guard, the settings, `.env` files, any live or paid call, and any change to an arm's prompts, tools or model ids. W, D and N are pinned whole.
- **Not here:** Rate limits, the platform cost script and the billing split. Those are the user's live steps.

## Paths

```paths
src/pharma_eval/agent/config.py
src/pharma_eval/agent/llm.py
src/pharma_eval/agent/gateway.py
src/pharma_eval/agent/cli.py
src/pharma_eval/agent/cli_check.py
tests/conftest.py
tests/pharma_eval/test_direct_api.py
tests/fixtures/agent/direct_api/
docs/evaluation.md
```

Touch no other file. Touch `gateway.py` only to reuse its header helper, if it must be made importable.

## Docs

- **`docs/evaluation.md`:** Add one short paragraph where it says the model calls go through the AI Gateway. It names the `route` setting, says the default is `gateway`, and says the `anthropic` route needs a key the user sets up and is not used in any B3 run yet.
- Fix any docstring in a touched file that the change makes false, such as `cli.py`'s module docstring.

## Checks

- `timeout 900 uv run pytest tests/pharma_eval/test_direct_api.py < /dev/null`, plus the existing test files for each module you touch, by file.
- The fast check, `uv run python scripts/b2/fast_checks.py < /dev/null`, must say CLEAN. Exit 3 means no slot came free, so run it again.
- **Budget:** `eval` source has no headroom of its own tonight. The `eval-budget-5` raise is for `b3-families` only. If the fast check fails only on the `eval` line budget, stop unpushed and report the added source and test lines, the ratio and the diff size. The lead briefs a budget branch for this branch only, from your counts, and then asks you to `git merge b3`, run the fast check again and push. Any other failure, fix it.
- Push `op/b3-direct-api` with `git push origin op/b3-direct-api` once the fast check is CLEAN. Then run `uv run python scripts/b2/ci_wait.py op/b3-direct-api <full tip SHA> --worktree <your worktree> < /dev/null` in the background. CI must be fully green.

## Report

- The base SHA, the `eval` source and test counts at your base and at your tip, the added lines and the test ratio.
- The file and line where a record takes its model, under rule 3.
- What you found when you looked for an SDK feature before writing code, under Library first.
- Whether `tests/conftest.py` needed a change.
- The four counts: fast check exit 3s, denied calls, fix rounds and `git merge b3` commits.

size estimate: 200 changed lines.

| Part | Estimate |
|---|---|
| `eval` source: route field +3, the classmethod +20, the runner and preflight switch +12, docstrings +5 | +40 |
| `eval` tests: rules 1 to 5, table-driven, at most 1.2 times source | +48 |
| Fixture, one recorded response | +25 |
| Docs | +6 |

## Rulings already made

- **The user's go:** The reversal of the 2026-11-24 gateway decision is the user's, typed in toq's session at about 23:49Z. Offline code only.
- **SDK only:** Calls go through the `anthropic` SDK client only. No hand-written HTTP, no response parsing of our own and no retry loop. `anthropic` is already a dependency, so nothing new is added. A new dependency is a hard limit: stop.
- **Gateway stays:** The gateway path stays callable and unchanged, and it stays the default.
- **No arm changes:** No arm's prompts, tools or model ids change.
- **Size stop line:** Stop and report if the diff passes 400 changed lines.
- **Merging b3:** Do not `git merge b3` unless the lead asks. If it does, its message names the `ci_wait.py` option to use. `git fetch` is denied, so a merge always uses the local ref.
- **olliz:** olliz's checks for this item are folded in. olliz rules before the merge.

## Key requirements

- **Keep the plan current:** Only the lead edits the plan, `docs/plans/b3-plan.md`, so never edit it. If the work needs more or less than this brief says, stop and say so in your report, because that changes the scope.
- **Keep the implementation simple and in scope:** This brief is the whole scope. Write the least code that meets its acceptance rules. Give each acceptance rule one test, and put the edge cases of one rule in one table-driven test. Add no option, flag, setting or process code this brief does not name.

## Hard limits

- **Offline only:** No live calls, paid calls, deploys, grants, Genie use, warehouse use, AI Gateway calls, Anthropic API calls, Codex calls or Aura resets.
- **Secrets:** Never read or name `.env`, `.envrc`, `~/.databrickscfg`, `$PHARMA_SECRETS_DIR` or `~/.config/semantic-pharma`. Never read a real API key.
- **Tests:** No Docker tests, because the full suite runs in CI. Keep the load light, and run only your own test files.
- **B2 and MAIN:** Never write to, commit in, or run git or tmux against the B2 tree, the main checkout, `main`, `b2`, `b2-start` or the B2 sessions. Never read B2's sealed folder, question files or answer keys, the B3 sealed area, or `semantic-pharma-b3-scratch/`.
- **Data:** Never write under `data/`.
- **Git:** Never write under `.git/info`, change shared git config or start a git gc. Never force-push, and push only `op/b3-direct-api`. Stage by path.
- **Warehouse:** `1ad956697a680c71` is never touched.
- **Guard:** The guard refuses a bare `eval` path argument, so use a full path. A denied command is a finding. Report it, and do not retry it another way.

## No stalls

- End every script or long command with `< /dev/null`. A stray prompt then gets end of input and exits.
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 900 uv run pytest tests/pharma_eval < /dev/null`. Exit code 124 means the run timed out. Report it.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- Run and probe scripts write one line per step to a log file in scratch. If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Poll GitHub at most once every 60 seconds. `ci_wait.py` already does.
