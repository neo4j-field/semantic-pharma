# Brief: x-live-ops

**Track:** X, the live script bodies step C-3 needs, part 1. **Branch:** `wp/x-live-ops`. **Written:** 2026-11-28T16:15Z by the lead.

## Goal

Write the bodies of three approved live scripts in `scripts/live/`. Today each is a stub that refuses to run. The lead runs them from its own worktree at step C-3 and again at C-7. Each body calls code that already exists and copies none of its logic, the same way `scripts/live/regenerate_data.py` calls the generator.

- `reload_warehouses.py`, the approved action "Reload both warehouses": load `data/` into Databricks `pharma_demo` and the Fabric Lakehouse `SUPPLY_DEMO`, then verify both against the manifest. Reuse the code behind `pharma-load databricks`, `pharma-load fabric` and `pharma-load verify` in `src/pharma_load/cli.py`.
- `redeploy_genie.py`, the approved action "Redeploy Genie": run only the Genie part of the Databricks deploy plan, built in memory from `data/manifest.json` and `data/`. Reuse `pharma_semantic.databricks.deploy` and the plan builder in `pharma_semantic.databricks.compile`. Find the plan section or step that creates or updates the Genie space, and run only that.
- `reset_aura.py`, the approved action "Reset Aura": wipe the scored Neo4j instance, load the knowledge layer and write the snapshot. Reuse `run_reset` in `src/pharma_semantic/neo4j/cli.py`, with its identity gate. Aura is never paused.

`deploy_layers.py` is not in this branch. A later branch `x-live-deploy` writes it, with the live key check.

## Acceptance rules

1. **Guard first:** Each script calls `guard.require_ready()` before it loads a setting or a credential. When the guard refuses, no live call is made and nothing is written.
2. **Shared warehouse:** `reload_warehouses.py` and `redeploy_genie.py` refuse, before any write, when the configured warehouse id is `SHARED_WAREHOUSE_ID` from `pharma_infra.databricks.warehouse`. `redeploy_genie.py` also refuses when the Genie space runs on that warehouse. Follow `scripts/live/federation_check.py` for both checks.
3. **Fixed calls:** Each script takes no argument, option or flag. Each runs the existing code with the repo's `data/manifest.json` and `data/` under `guard.ROOT`, and the defaults that code already has. `reset_aura.py` uses the scored instance only, never the dev selector.
4. **Reload order:** `reload_warehouses.py` loads Databricks, then Fabric, then runs the verify for both platforms. A failed load stops the script with a nonzero exit before the next step.
5. **Genie only:** `redeploy_genie.py` runs only the Genie step or section of the plan. Every other plan step stays unrun.
6. **Aura gate:** `reset_aura.py` writes nothing unless `db.info()` returns the recorded id, which `run_reset` already checks. It never calls a pause.
7. **One line per step:** Each script prints one line per step and a last line that names its result, such as the verify result, the Genie space id or the snapshot hash and path.

## Paths

```paths
scripts/live/reload_warehouses.py
scripts/live/redeploy_genie.py
scripts/live/reset_aura.py
```

Matching tests go in `tests/scripts/`, in one new file such as `tests/scripts/test_live_ops.py`. Do not use the `test_b2_` prefix, because the launch script refuses an unpinned `test_b2_` file.

## Docs to update

Only each script's own docstring. Keep each stub's first line, such as "Approved live action: reset Aura. Aura is never paused."

## Checks

- `uv run python scripts/b2/fast_checks.py < /dev/null`. It must end with `CLEAN`. Exit 3 means no slot came free, so run it again.
- `timeout 600 uv run pytest tests/scripts/test_live_ops.py < /dev/null`.
- Push `wp/x-live-ops` and run `uv run python scripts/b2/ci_wait.py wp/x-live-ops <full sha> --worktree <your full worktree path> < /dev/null` in the background. It must exit 0.
- Do not run a live script yourself. The guard hook allows them only from the lead's worktree, and the lead runs them after the merge.

size estimate: 220 changed lines

## Tests

One test per rule, with the guard, the settings and every client patched. No test makes a live call, recorded or not. Rules 1 and 2 are one table-driven test over the three scripts. Rule 3 needs no test of its own: the rule 4, 5 and 6 tests check the paths and the instance they pass. Rule 7 is checked inside those same tests.

## Rulings already made

- **Bodies are not pinned:** When the lead merges this branch, it records each body's sha256 in the audit log. A later change to a merged body is a `blocked.md` entry. So keep each body to the calls above.
- **Expected Aura id:** `run_reset` needs the id that `db.info()` must return. Read it from the setting where the runbook `docs/runbooks/neo4j-aura.md` records it, through the existing settings code. If the only place for it is a file the rules forbid you to read, such as `.env` or `~/.config/semantic-pharma`, or no setting holds it, stop before you push and report. Do not add a setting.
- **No new settings or dependencies:** Use only the settings and the clients the reused code already reads. A missing setting is a report, not a new setting.
- **No Neo4j layer build here beyond the reset:** The reset loads the knowledge layer, so `deploy_layers.py` does not load Aura again.
- **Never:** No call pauses Aura, touches warehouse `1ad956697a680c71`, deletes a resource or grants to a new principal.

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
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 600 uv run pytest tests/scripts/test_live_ops.py < /dev/null`. Exit code 124 means the run timed out. Report it.
- The full suite runs only in CI. Run only the test files you change locally.
- `ci_wait.py` has its own deadline. Run it in the background with no `timeout`.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Do not end your turn while a fast check or `ci_wait.py` you started is still running. Wait for its notice, then send the final report.
