# Brief: x-genie-keep-title

**Track:** C-3 fix, under BLK-24. **Branch:** `wp/x-genie-keep-title`. **Written:** 2026-11-28T20:25:33Z by the lead.

## Goal

The second C-3 deploy attempt failed at the Genie step with `AlreadyExists`. The update sent `title="Pharma semantic layer"`, so the workspace tried to rename the bench space's file to `Pharma semantic layer.geniespace.json`. Another space in that folder already has that name. The operator ruled option (c): the update sends no title, and the configured space keeps its own title. After this merges and CI is green, the lead reruns `scripts/live/deploy_layers.py` as the third and last attempt.

The update call is in `src/pharma_semantic/databricks/deploy_live.py`, `LiveClient._upsert_genie`, at the `api.update_space(...)` call. The SDK's `GenieAPI.update_space` leaves out every field that is `None`, and its docstring says "omitted fields keep their current values".

## Acceptance rules

1. **No title on update:** `_upsert_genie` passes no `title` to `update_space`. The create path still sends the title, because a new space needs one. This applies both when `GENIE_SPACE_ID` is set and when a space is found by title. A space found by title already has that title, so the result is the same either way and the code needs no branch.
2. **Whole request body:** The test for rule 1 checks the HTTP request the SDK would send, not only the keyword arguments. Build a real `databricks.sdk.service.dashboards.GenieAPI` over a stub whose `do(method, path, body=..., headers=...)` records its arguments. Point `LiveClient`'s Genie API at it, and run `_upsert_genie` with `GENIE_SPACE_ID` set and a body from the real compile, as `_genie_body()` or the compiled plan gives it. Assert all three of these:
   - The body's keys are exactly `description`, `serialized_space` and `warehouse_id`.
   - No string anywhere in the body equals the space title. That includes every string inside the parsed `serialized_space` JSON, walked recursively.
   - The parsed `serialized_space` has no `title` or `display_name` key at its top level or under any space-level config object.
   If the compiled `serialized_space` does carry the space title anywhere, report where before you change anything. The fix is still in scope: remove it there too, and the lead logs the ruling.
3. **Configured id only:** Add one test that runs the genie section the way the live deploy does: `cli.main(["deploy", ..., "--section", "genie"])`, with `PHARMA_GENIE_SPACE_ID` set in the environment, as `scripts/live/deploy_layers.py` runs it. Use a fake workspace whose `list_spaces` and `create_space` fail the test if they are called. Assert that the only Genie write is one `update_space` on the configured id, and that no list call ran. Follow `tests/scripts/test_live_deploy.py` or `tests/pharma_semantic_databricks/live_deploy/test_cli.py` for how to call `cli.main` with a fake workspace.
4. **Existing tests:** Update the `FakeGenie.update_space` fake in `tests/pharma_semantic_databricks/live_deploy/conftest.py`, which reads `kwargs["title"]`. Update any existing test that expects a title on update. Leave the create tests and the `_find_space` tests as they are.
5. **Repeat safety:** In your report, confirm from the code that the genie section writes nothing before `update_space`. The failed attempt then left no partial Genie write, and the third attempt's repeated build, metadata and domains calls are safe to repeat as before.

Do not change `scripts/live/deploy_layers.py`. Its merged hash is recorded, and a change to it would be a stop. Do not change the create path, `_find_space` or `_verify_genie_target`.

## Paths

```paths
src/pharma_semantic/databricks/deploy_live.py
tests/pharma_semantic_databricks/live_deploy/conftest.py
tests/pharma_semantic_databricks/live_deploy/test_sql_and_genie.py
tests/pharma_semantic_databricks/live_deploy/test_cli.py
tests/scripts/test_live_deploy.py
```

## Docs to update

Update the `_upsert_genie` docstring to say the update keeps the space's own title. No other doc changes.

## Checks

- `uv run python scripts/b2/fast_checks.py < /dev/null`. It must end with `CLEAN`. Exit 3 means no slot came free, so run it again.
- `timeout 900 uv run pytest tests/pharma_semantic_databricks/live_deploy tests/scripts/test_live_deploy.py < /dev/null`.
- Push `wp/x-genie-keep-title`, then run `uv run python scripts/b2/ci_wait.py wp/x-genie-keep-title <full sha> --worktree <your full worktree path> < /dev/null` in the background. It must exit 0.
- Make no live call. Never run `scripts/live/` scripts, and never read env or credential files.

size estimate: 80 changed lines

## Rulings already made

- **BLK-24 option (c):** This is the operator's ruling. Options (a) and (b) are refused, because the space that holds the default title runs on the never-touch warehouse.
- **No branch on the id:** The update drops the title on both update paths. A space found by title already has it, so one call shape is the least code.
- **Live script unchanged:** The live script already requires `PHARMA_GENIE_SPACE_ID` and refuses a space on the shared warehouse. This branch only proves that the genie section then targets that id.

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
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 900 uv run pytest tests/pharma_semantic_databricks/live_deploy < /dev/null`. Exit code 124 means the run timed out. Report it.
- The full suite runs only in CI. Run only the test files you change locally.
- `ci_wait.py` has its own deadline. Run it in the background with no `timeout`.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Do not end your turn while a fast check or `ci_wait.py` you started is still running. Wait for its notice, then send the final report.
