# Brief: x-ic-goal-members

**Track:** X, the operator's BLK-26 condition. **Branch:** `wp/x-ic-goal-members`. **Written:** 2026-11-28T21:30Z by the lead.

## Goal

Write one new read only live script, `scripts/live/ic_goal_members.py`. It checks that the arm principals for two scored questions see the full `core.ic_goal` table. The table has the POL-IC-03 row filter in `semantic/databricks/governance/40_governance.sql:13-24`, which passes all rows for a member of `FIELD_SALES` or `COMP_ANALYST` and none for anyone else. The arms sign in as the question role's principal, the same way `open_runner` in `src/pharma_eval/agent/cli.py:181-220` does. The lead runs the script once from its own worktree after the merge.

For each of the roles `FIELD_SALES` and `COMP_ANALYST`, the script signs in as that role's principal and runs this one statement on the bench warehouse:

```sql
SELECT is_account_group_member('FIELD_SALES') OR is_account_group_member('COMP_ANALYST')
```

Reuse what exists, and copy none of its logic:

- `load_principals` and `resolve_application_ids` from `pharma_eval.agent.principals`, with `eval/config/principals.yaml` under `guard.ROOT`;
- `load_harness_config` and `HarnessConfig.databricks_endpoint()` from `pharma_eval.agent.config`, with `eval/config/harness.yaml` under `guard.ROOT`;
- `databricks_backend` and `DbApiBackend.execute` from `pharma_eval.agent.sql_backends`, which already sign in per principal. `check_governance` in `pharma_eval/agent/governance_check.py` shows the call shape.

## Acceptance rules

1. **Guard first:** The script calls `guard.require_ready()` before it loads a setting or a credential. When the guard refuses, no live call is made.
2. **Bench warehouse only:** The script refuses before any sign-in unless the endpoint's HTTP path is exactly `/sql/1.0/warehouses/581c0f2b3ff0030c`. That also refuses the shared warehouse, `SHARED_WAREHOUSE_ID` from `pharma_infra.databricks.warehouse`, and any path set through the HTTP path env. Reuse a bench id constant if one already exists. Otherwise add one module constant in the script.
3. **Fixed roles and statement:** The script takes no argument, option or flag. It checks exactly the two roles above, in that order, each with the one statement above, as that role's principal.
4. **Result per role:** It prints one line per role with the role, the principal's name and `true` or `false`, and writes the same lines with a time stamp to a log file in a new scratch folder `guard.B1_DONE.parent / "ic_goal_members"`. A failed sign-in or statement for a role prints that role with the error and goes on to the next role. The output names no host, client id, secret, token or env value.
5. **Exit code:** It exits 0 only when both roles gave `true`. It exits 1 when the guard or rule 2 refuses, a setting is missing, a role failed, or any role gave `false`.

## Paths

```paths
scripts/live/ic_goal_members.py
```

Matching tests go in one new file, `tests/scripts/test_ic_goal_members.py`. Do not use the `test_b2_` prefix, because the launch script refuses an unpinned `test_b2_` file.

## Docs to update

Only the script's own docstring. Its first line is "Approved live action: check that the ic_goal arm principals are in an allowed group, on the benchmark warehouse." Say that it reads only, and give the exit codes.

## Checks

- `uv run python scripts/b2/fast_checks.py < /dev/null`. It must end with `CLEAN`. Exit 3 means no slot came free, so run it again.
- `timeout 600 uv run pytest tests/scripts/test_ic_goal_members.py < /dev/null`.
- Push `wp/x-ic-goal-members` and run `uv run python scripts/b2/ci_wait.py wp/x-ic-goal-members <full 40-hex sha> --worktree <your full worktree path> < /dev/null` in the background. It must exit 0.
- Do not run a live script yourself. The guard hook allows them only from the lead's worktree, and the lead runs them after the merge.

size estimate: 160 changed lines

## Tests

Patch the guard, the settings, the principals and the backend. No test makes a live call, recorded or not.

- Rule 1: the guard refuses, and no backend is built.
- Rule 2: one table-driven test over the bench path, the shared warehouse path and another path. Only the bench path reaches sign-in.
- Rules 3, 4 and 5: one table-driven test over the outcomes both true, one false, and one statement error. Each row checks the statement and principal each call got, the printed lines and the exit code. One row checks that no secret value from the fake principal appears in the output.

## Rulings already made

- **Operator ruling on BLK-26, 2026-11-28T21:30:14Z:** The check runs as each arm principal on the bench warehouse 581c0f2b3ff0030c only. It is read only, and a `false` is a stop with no drop.
- **Body hash:** When the lead merges this branch, it records the body's sha256 in the audit log. A later change to the merged body is a `blocked.md` entry.
- **No new settings or dependencies:** Use only the settings and the clients the reused code already reads. A missing setting is a report, not a new setting.
- **No SDK group list:** The check reads membership only through the SQL function as the principal. Do not read the workspace group list.
- **Never:** No call touches warehouse `1ad956697a680c71`, writes to any table, deletes a resource or grants to a principal. Never read or name `.env`, `.envrc`, `~/.databrickscfg`, `$PHARMA_SECRETS_DIR` or `~/.config/semantic-pharma`.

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
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 600 uv run pytest tests/scripts/test_ic_goal_members.py < /dev/null`. Exit code 124 means the run timed out. Report it.
- The full suite runs only in CI. Run only the test files you change locally.
- `ci_wait.py` has its own deadline. Run it in the background with no `timeout`.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Do not end your turn while a fast check or `ci_wait.py` you started is still running. Wait for its notice, then send the final report.
