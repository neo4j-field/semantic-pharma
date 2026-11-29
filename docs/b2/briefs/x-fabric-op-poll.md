# Brief: x-fabric-op-poll

**Track:** X, a C-3 fix for the Fabric load. **Branch:** `wp/x-fabric-op-poll`. **Written:** 2026-11-28T17:58Z by the lead.

## Goal

The C-3 reload at 17:56Z loaded Databricks, then stopped on the first Fabric Load Table call. Fabric answered 202 with a `Location` on a regional host, `https://wabi-west-us-redirect.analysis.windows.net/v1/operations/<id>`. `FabricClient._wait` in `src/pharma_load/fabric_api.py` polls `Location`, and `_send` refuses any URL not under `FABRIC_API/`, so the load raised `GET https://wabi-west-us-redirect.analysis.windows.net/v1/operations/<id> is not under https://api.fabric.microsoft.com/v1/`.

Fabric's Get Operation State API is `GET https://api.fabric.microsoft.com/v1/operations/{operationId}`, and every long-running 202 carries the id in `x-ms-operation-id`. Poll that URL instead of `Location`, so the load works and the token still never leaves `FABRIC_API`.

Read these first:

- `src/pharma_load/fabric_api.py`, the module docstring, `send_for_result`, `_send` and `_wait`.
- `tests/pharma_load/test_fabric_api.py` lines 1 to 30, 592 to 595 and 621 to 633.
- `tests/fixtures/azure/fabric/load_table_202.json` and `operation_succeeded.json`.

## Acceptance rules

1. **Poll by operation id:** After a 202, the client polls `{FABRIC_API}/operations/{x-ms-operation-id}`, and `send_for_result` reads `{FABRIC_API}/operations/{x-ms-operation-id}/result`. The `Location` header is not read. A 202 with no `x-ms-operation-id` raises `FabricApiError`. Change the existing no-`Location` test into the no-operation-id test.
2. **Never off the Fabric API:** A 202 whose `Location` is on another host, including the regional `wabi-*.analysis.windows.net` form, is polled at the Fabric API operation URL, and no request goes to the other host. Change the existing `EVIL` test in place: add the regional host to its table, give it a succeeded poll, and assert that every request the transport received is under `FABRIC_API/`. It replaces the "is never polled" assertion.

## Paths

```paths
src/pharma_load/fabric_api.py
tests/pharma_load/test_fabric_api.py
tests/fixtures/azure/fabric/
```

## Docs to update

- The `fabric_api.py` module docstring, lines 5 to 13: say that a 202 is polled at the operation URL built from `x-ms-operation-id`, and drop `Location` from the off-host sentence. Keep `continuationUri` there. Load the `no-emdash` skill first.
- The test module docstring at `tests/pharma_load/test_fabric_api.py` lines 21 to 23, to match.

## Checks

- `uv run python scripts/b2/fast_checks.py < /dev/null`. It must end with `CLEAN`. Exit 3 means no slot came free, so run it again.
- `timeout 900 uv run pytest tests/pharma_load < /dev/null`.
- Push `wp/x-fabric-op-poll` and run `uv run python scripts/b2/ci_wait.py wp/x-fabric-op-poll <full sha> --worktree <your full worktree path> < /dev/null` in the background. It must exit 0.

size estimate: 30 changed lines

## Rulings already made

- **Route, at 17:58Z:** Build the poll URL from `x-ms-operation-id`. Do not widen the `FABRIC_API/` check in `_send`, add an allowed host list, or follow redirects. The host check stays as it is.
- **No id check:** Do not parse or validate the operation id. The URL still starts with `FABRIC_API/`, so `_send`'s check holds.
- **Line budget:** Do not add net source lines if you can avoid it. Change the two tests in place. The pinned 1.2 test ratio applies once the branch adds a source line, so keep the test change about as long as the source change. If the fast check fails a budget, stop before you push and report the number. Do not cut a rule to fit.
- **Offline:** Add no live call, recorded or not. The lead reruns the reload after the merge.
- **No other change:** Do not touch `fabric_items.py`, the loader, retries or paging.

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
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 900 uv run pytest tests/pharma_load < /dev/null`. Exit code 124 means the run timed out. Report it.
- The full suite runs only in CI. Run only the test files you change locally.
- `ci_wait.py` has its own deadline. Run it in the background with no `timeout`.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Do not end your turn while a fast check or `ci_wait.py` you started is still running. Wait for its notice, then send the final report.
