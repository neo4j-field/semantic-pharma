# Brief: c-federation-check

**Track:** Phase 4, step C-2: the federation check. **Branch:** `wp/c-federation-check`. **Written:** 2026-11-28T05:53:23Z by the lead.

## Goal

Write the body of `scripts/live/federation_check.py`, which is a stub today. The lead runs it once on the benchmark warehouse, from its own worktree on `b2`, after this branch merges. The results fill three open slots in the design doc: O-3, the federation time budget per reference query; O-4, the arm D cells that depend on federation; and O-29, whether Genie's own spend is visible. The run also answers two questions from the `l-certified-sql` review.

The check reads only. It creates, alters, grants and drops nothing. It writes one results file and one log line per step, both in scratch, and the lead writes the results up under `docs/b2/`.

Read these first:

- `docs/plans/fix-benchmarking.md` section 6, the "Federation check" bullet, and the C-2 row of section 9.
- `docs/b2/design.md` section 3 (the exposure table and the "Federation row" bullet) and the O-3, O-4 and O-29 rows of the open items table.
- `scripts/live/guard.py`, `scripts/live/regenerate_data.py` and `tests/scripts/test_regenerate_data.py`, for the shape of a live script and its test.
- `semantic/shared/certified/`, the two certified `.sql` files.

## Acceptance rules

1. **Guard first:** `main` calls `guard.require_ready()` before it loads any setting or credential, as `regenerate_data.py` does. It signs in through the existing Databricks SDK helpers in `pharma_infra.core.databricks` and checks the warehouse identity with `pharma_infra.databricks.warehouse.verify_named_warehouse`. It refuses to run when the warehouse id is `1ad956697a680c71`.
2. **Fixed check list:** The script runs one fixed list of read-only statements, built from committed files, with no option or flag:
   - each certified `.sql` file under `semantic/shared/certified/`, with its parameters bound to one fixed sample value set;
   - one plain recursive CTE walk over the foreign `supply_demo` BOM table, to show whether a recursive walk works through federation, bounded by depth as the certified files are, with no `MAX RECURSION LEVEL`;
   - one aggregate query on each live metric view whose committed definition reads `supply_demo`;
   - one Genie question about the supply network through the existing Genie client in `pharma_eval.agent.genie`, on the live Genie space.
   Each statement runs 3 times. The results file records, per check: its name, ok or the error text, the row count, and each run's wall time and the warehouse's reported duration where the API gives one. Every check runs even when an earlier one fails.
3. **Genie spend:** For O-29, the results file records whether the Genie response or a read of `system.billing.usage` for the run's window shows Genie's own usage apart from the warehouse's. A read that fails is recorded as not visible, with its error text, and is not a script failure.
4. **Output and exit:** The script writes the results as one JSON file and one log line per step, under `~/projects/neo4j-field/semantic-pharma-b2-scratch/federation/`. It writes nothing in the git worktree. It exits 0 when every check ran, even if some failed, and nonzero only when it could not sign in or the guard refused. The last line printed is the results file path.
5. **Tests:** The tests run the check list against a fake SQL runner and a fake Genie client. One table-driven test covers a passing check, a failing check that does not stop the next one, and the 3 timed runs. One test covers the warehouse id refusal. No test connects to anything.

## Paths

```paths
scripts/live/federation_check.py
```

The fence adds `tests/scripts/` for you. Put the tests in `tests/scripts/test_federation_check.py`. The scripts package has no source line budget, but the 1.2 test ratio applies.

## Docs to update

Only the script's docstring: what it runs, what it writes and its exit codes.

## Checks

- `uv run python scripts/b2/fast_checks.py < /dev/null`. It must end with `CLEAN`. Exit 3 means no slot came free, so run it again.
- Push `wp/c-federation-check` and run `uv run python scripts/b2/ci_wait.py wp/c-federation-check <full sha> < /dev/null` in the background. It must exit 0.
- Never run the script yourself. Only the lead runs a live script, after the merge.

size estimate: 250 changed lines

## Rulings already made

- **Read only:** The check runs SELECTs and one Genie question. It deploys no certified function. The `l-certified-sql` question of whether `RETURNS TABLE` with no column list deploys is answered at C-3, when `deploy_layers.py` creates the functions. The other question, whether the depth bound without `MAX RECURSION LEVEL` holds, is answered here by the two certified files and the plain walk.
- **No cap row:** C-2 has no row in the approval money table. The check is a fixed short list, 3 runs each and one Genie question, so its spend is small. Add no retry loop and no extra Genie question.
- **Live metric views:** The check queries the metric views as they are live today. A view that is not deployed is recorded as missing, not as a failure.
- **Results:** The lead turns the results file into the design doc slot fills and a results page under `docs/b2/`. The script writes no docs.
- **Credentials:** Never read or name the secret files. Use only the existing settings and SDK helpers.

## Key requirements

### Keep the plan current

- Only the lead edits the plan. It holds the status of every phase.
- The lead updates the plan when a phase starts, when a checklist item is done, when a track stops and when a phase ends. Each update carries the time from `date -u`.
- Adding or removing work changes the scope, so it goes to the lead's blocked list, not into the plan. A builder reports such a need to the lead in its report.
- The lead does not start the next phase until the plan shows the current one Complete or Blocked.

### Keep the implementation simple and in scope

- The proposal's section 6 list and section 9 steps are the whole scope. An idea outside them goes in your report as a follow-up, and the lead puts it under "Later" in the audit log.
- Write the least code that meets the acceptance rules above. A maintained library or stock tool beats hand-written code.
- Each acceptance rule gets one test. Edge cases of one rule go in one table-driven test.
- Add no option, flag, setting, abstraction or process that the plan does not name.

## No stalls

- End every script or long command with `< /dev/null`. A stray prompt then gets end of input and exits.
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 900 uv run pytest tests/scripts < /dev/null`. Exit code 124 means the run timed out. Report it.
- `ci_wait.py` has its own deadline. Run it in the background with no `timeout`.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Do not end your turn while a fast check or `ci_wait.py` you started is still running. Wait for its notice, then send the final report.
