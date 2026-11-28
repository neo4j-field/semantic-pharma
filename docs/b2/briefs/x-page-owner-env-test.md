# Brief: x-page-owner-env-test

**Track:** C-3, the test half of the BLK-21 fix. **Branch:** `wp/x-page-owner-env-test`. **Written:** 2026-11-28T19:06:07Z by the lead.

## Goal

`wp/x-page-owner-env` fills `PAGE_OWNER_ID` from `PHARMA_PAGE_OWNER_ID` in `_deployment_vars` in `src/pharma_semantic/databricks/cli.py`. It was split by path on the pinned test ratio, so it merges with no test. This branch adds the test. It starts from `b2` after `x-page-owner-env` has merged.

## Acceptance rules

The rules are the two rules of `docs/b2/briefs/x-page-owner-env.md`:

1. **Env fills the page owner:** With `PHARMA_PAGE_OWNER_ID` set, a live `pages` deploy no longer refuses for `PAGE_OWNER_ID`, and every page step carries that id in `owner_ids`.
2. **The flag still wins, and the refusal stays:** A `--var PAGE_OWNER_ID=<id>` overrides the env value. With neither set, the refusal is unchanged, and no call is made.

**Test:** One table-driven test in `tests/pharma_semantic_databricks/live_deploy/test_cli.py`, with rows for env only, env plus flag, and neither. The first build already wrote it as `test_cli_pages_owner_from_env_or_flag`, in commit 392e95d. Read it with `git show 392e95d:tests/pharma_semantic_databricks/live_deploy/test_cli.py` and add that test. Keep it lean. Use a fake id such as `owner-123`.

## Paths

```paths
tests/pharma_semantic_databricks/live_deploy/test_cli.py
```

**Line budget:** The branch adds no source line, so the test ratio does not apply. The semantic tests budget is warn-only, and its payback waits until B2.b ends, under the operator's ruling stamped 15:55Z.

## Docs to update

None.

## Checks

- `uv run python scripts/b2/fast_checks.py < /dev/null`. It must end with `CLEAN`. Exit 3 means no slot came free, so run it again.
- `timeout 900 uv run pytest tests/pharma_semantic_databricks/live_deploy/test_cli.py < /dev/null`.
- Push `wp/x-page-owner-env-test` and run `uv run python scripts/b2/ci_wait.py wp/x-page-owner-env-test <full sha> --worktree <your full worktree path> < /dev/null` in the background. It must exit 0.
- Make no live call. Never read `b2-live.env` or any env file.

size estimate: 40 changed lines

## Rulings already made

- **Split:** See the split ruling at 19:06:07Z in `docs/b2/briefs/x-page-owner-env.md`.
- **No source change:** Change no file under `src/`.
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
