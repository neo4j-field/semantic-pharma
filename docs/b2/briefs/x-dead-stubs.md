# Brief: x-dead-stubs

**Track:** X, B-10, the Tests row. **Branch:** `wp/x-dead-stubs`. **Written:** 2026-11-28T23:15:51Z by the lead.

## Goal

Proposal section 6 says to delete tests of deleted code. `r-run-scripts` deleted `scripts/runs/` and its tests at b2 93c5edc. Its reviewer found a shared fixture and two stub files that only those deleted tests used, and two docs that still describe them. This branch removes that dead code and fixes the two docs.

## Acceptance rules

1. `tests/scripts/conftest.py` and `tests/scripts/stubs/`, which holds `pgrep` and `stat`, are gone. First check that no test on b2 uses `stub_pgrep`, `STUBS`, `PGREP_ROOT` or `tests/scripts/stubs`, and put that grep's output in your report. If anything still uses one, keep it and report it.
2. `docs/benchmark-overview.md` line 101, the "Arm D redeploy" bullet, no longer says that the user approves a dry run and a live deploy in two dialogs. `scripts/live/deploy_layers.py` has no dry run. Read that script and say in one plain sentence what the live deploy does, or cut the sentence. Change nothing else in the file.
3. `docs/review-code.md` no longer lists `tests/scripts/test_run_scripts.py` or the three `tests/scripts/test_databricks_layer_*.py` files as files that still exist. Mark each of those rows as deleted in B2, in the style the table already uses, or remove the rows. Change nothing else in the file.
4. The deletion needs no new test. A CI suite that passes on the tip is the proof.

## Paths

```paths
tests/scripts/conftest.py
tests/scripts/stubs/
docs/benchmark-overview.md
docs/review-code.md
```

## Docs to update

The two docs in rules 2 and 3.

## Checks

- `uv run python scripts/b2/fast_checks.py < /dev/null` until it ends with `CLEAN`. Exit 3 means no slot came free, so run it again.
- `timeout 600 uv run pytest tests/scripts < /dev/null` must pass.
- Push `wp/x-dead-stubs` and run `uv run python scripts/b2/ci_wait.py wp/x-dead-stubs <full 40-hex sha> --worktree <your full worktree path> < /dev/null` in the background. It must exit 0.

size estimate: 10 changed lines, plus the deleted files

## Rulings already made

- **Deletions:** A file deleted whole does not count toward the 400-line stop.
- **`r-go-rules`:** That open branch owns `src/pharma_eval/scoring/`, `src/pharma_eval/agent/plan.py`, `docs/pipeline.md` and `docs/runbooks/eval-and-teardown.md`. Do not touch them.
- **Never:** Never read or name `.env`, `.envrc`, `~/.databrickscfg`, `$PHARMA_SECRETS_DIR` or `~/.config/semantic-pharma`. Never read the sealed area or `runs-local/`. Never run a live script. Builders cannot remove untracked files, so make no probe files. Delete tracked files with `git rm <path>`.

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
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 600 uv run pytest tests/scripts < /dev/null`. Exit code 124 means the run timed out. Report it.
- The full suite runs only in CI. Run only the test folder named above locally.
- `ci_wait.py` has its own deadline. Run it in the background with no `timeout`.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Do not end your turn while a fast check or `ci_wait.py` you started is still running. Wait for its notice, then send the final report.
