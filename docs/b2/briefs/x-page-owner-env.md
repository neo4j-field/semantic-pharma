# Brief: x-page-owner-env

**Track:** C-3, the fix for BLK-21. **Branch:** `wp/x-page-owner-env`. **Written:** 2026-11-28T19:00:46Z by the lead.

## Goal

The C-3 deploy refused before any call with `live deploy needs --var PAGE_OWNER_ID=...`. The fixed live script `scripts/live/deploy_layers.py` passes no `--var`. `_deployment_vars` in `src/pharma_semantic/databricks/cli.py` already fills `WAREHOUSE_ID`, `PARENT_PATH` and `GENIE_SPACE_ID` from env settings. This branch fills `PAGE_OWNER_ID` the same way, from `PHARMA_PAGE_OWNER_ID`.

## Acceptance rules

1. **Env fills the page owner:** `_deployment_vars` gains one pair, `("PAGE_OWNER_ID", "PHARMA_PAGE_OWNER_ID")`. With `PHARMA_PAGE_OWNER_ID` set, a live `pages` deploy no longer refuses for `PAGE_OWNER_ID`, and the page steps carry that id in `owner_ids`.
2. **The flag still wins, and the refusal stays:** A `--var PAGE_OWNER_ID=<id>` overrides the env value, as for the other settings. With neither set, the refusal is unchanged.

**Test:** One table-driven test in `tests/pharma_semantic_databricks/live_deploy/test_cli.py`, through `main([...])` with the fake workspace, with rows for env only, env plus flag, and neither. Reuse the fixtures already in that file. Use a fake id such as `owner-123`, never a real one.

## Paths

```paths
src/pharma_semantic/databricks/
tests/pharma_semantic_databricks/live_deploy/test_cli.py
docs/runbooks/fabric-databricks.md
```

**Split, at 19:06:07Z:** The first build at 392e95d failed two pinned checks: the semantic source budget, at +1 line over budget, and the test ratio, at 40 test lines for 1 source line. Pinned checks are not waived, so the work splits by path, as `l-gaps-both-n` did.
- **This branch:** It keeps the `cli.py` pair and the runbook sentence. In a new commit, it restores `test_cli.py` to the merge base. Do not rewrite or force push. It pays for the new source line by removing one line under `src/pharma_semantic/databricks/` that nothing calls or that repeats other code. Name it in the report. The paths block widens to that folder for this removal only. The gate is a CLEAN fast check, so the branch adds no net source line and no test line.
- **Second branch:** `wp/x-page-owner-env-test` carries the table-driven test from 392e95d, as `docs/b2/briefs/x-page-owner-env-test.md` gives it. It adds no source line.

**Line budget:** About 3 lines of code. The pinned 1.2 test ratio applies. If the fast check fails a budget or the ratio, stop before you push and report the counts.

## Docs to update

`docs/runbooks/fabric-databricks.md`: In the Variables bullet, say in one sentence that `PAGE_OWNER_ID` can come from `PHARMA_PAGE_OWNER_ID`. Load the `no-emdash` skill first.

## Checks

- `uv run python scripts/b2/fast_checks.py < /dev/null`. It must end with `CLEAN`. Exit 3 means no slot came free, so run it again.
- `timeout 900 uv run pytest tests/pharma_semantic_databricks/live_deploy/test_cli.py < /dev/null`.
- Push `wp/x-page-owner-env` and run `uv run python scripts/b2/ci_wait.py wp/x-page-owner-env <full sha> --worktree <your full worktree path> < /dev/null` in the background. It must exit 0.
- Make no live call. Never read `b2-live.env` or any env file.

size estimate: 40 changed lines

## Rulings already made

- **No live script change:** `scripts/live/deploy_layers.py` is a merged live script body. It stays as it is.
- **Name:** The setting is `PHARMA_PAGE_OWNER_ID`. The operator sets its value in `b2-live.env`, and the lead never reads it.
- **Scope:** Add no flag, no lookup of the current Databricks user, and no default owner.
- **Pinned files:** Do not touch `.claude/`, `.github/`, `CLAUDE.md`, `scripts/b2/codex-run.sh` or `scripts/live/guard.py`.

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
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 900 uv run pytest tests/pharma_semantic_databricks/live_deploy/test_cli.py < /dev/null`. Exit code 124 means the run timed out. Report it.
- The full suite runs only in CI. Run only the test files you change locally.
- `ci_wait.py` has its own deadline. Run it in the background with no `timeout`.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Do not end your turn while a fast check or `ci_wait.py` you started is still running. Wait for its notice, then send the final report.
