# Brief: launch-config

Branch `op/b3-launch-config`. Track: Phase 2, item "Batch config" (the launcher and watcher read it), plus Phase 3 backlog item 14, "`next` keeps the marker until the resume succeeds".

The operator's go for editing the pinned `scripts/b2/launch.py` and `scripts/b2/watcher.py` is BLK-1 in `docs/b3/blocked.md`, closed by toq's ruling at 2026-11-29T10:15Z. olliz reviews this branch as well as the reviewer. toq re-pins both files in `docs/b3/approval.md` after the merge. This branch never edits `docs/b3/approval.md` or any test that checks the pins.

## Goal

The launcher and the watcher take their batch values from `eval/config/batches/b3.yaml`, loaded with `batch_config.load` from `scripts/b2/batch_config.py` (merged on `b3` by `batch-config`). A bad config refuses to start. `launch.py next` deletes the stage stop marker only once the lead process is running.

## Acceptance rules

1. **The launcher reads the config:** `scripts/b2/launch.py` loads `eval/config/batches/b3.yaml` under its own `ROOT` through `batch_config.load` and takes from it: the branch, both tmux names, the worktrees folder, the state folder, the persona, the approval record, and the board, audit log and blocked files under the config's `records` folder. The hard-coded copies of those values go away. A test checks that each of those launcher values equals the loaded config's value.
2. **The watcher reads the config:** `scripts/b2/watcher.py` loads the same file the same way and takes from it: the scratch folder, the sealed folder (for its Codex logs), the state folder and the lead tmux name. The hard-coded copies go away. A test checks each one against the loaded config.
3. **A bad config refuses to start:** with a bad config file, `launch.py setup`, `launch.py start` and the watcher's start each exit non-zero and print one line that names the bad field, and the launcher starts no tmux session. One table-driven test covers the three, run against a copy of the scripts and a bad config in `tmp_path`, so the real file is never changed.
4. **`next` keeps the marker until the resume succeeds:** `launch.py next` deletes `stage-stop` only when, after the kickoff goes out, `lead_alive` finds the lead process. If the tmux call fails or no lead process is found, `next` refuses with exit 1 and a `next refused:` line, and the marker stays. One table-driven test: tmux fails, the lead process is not found, and the lead process is found (marker deleted).

Keep what `launch.py` and `watcher.py` do otherwise unchanged. `ROOT` still comes from `__file__`, so the config file path is fixed. Add no CLI flag, option or env variable to pick another config.

## Paths

```paths
scripts/b2/launch.py
scripts/b2/watcher.py
```

Tests go in `tests/scripts/test_b2_launch.py`, plus a new `tests/scripts/test_b2_watcher.py` if the watcher tests need one. Update the module docstrings of the two scripts where they name the hard-coded values. No other doc changes.

## Checks

- `timeout 300 uv run pytest tests/scripts/test_b2_launch.py < /dev/null`, plus the watcher test file if you add one, by file only.
- The fast check, `uv run python scripts/b2/fast_checks.py < /dev/null`, must say CLEAN.
- `uv run python scripts/b2/ci_wait.py op/b3-launch-config <full tip SHA> < /dev/null` in the background.
- **Expected CI red:** the approval pin test fails because `launch.py` and `watcher.py` no longer match their pinned hashes. That failure, naming only those two files, is expected until toq re-pins after the merge. Report it word for word. Any other failure is yours to fix. Never edit the pin test or `docs/b3/approval.md`.

size estimate: 220 changed lines

## Rulings already made

- The operator's go covers editing `launch.py` and `watcher.py` for the batch config and for item 14 only (toq, 10:15Z).
- The config path is fixed at `ROOT / "eval/config/batches/b3.yaml"`. No override.
- `batch_config.py` is imported, not copied. Both scripts run as `python scripts/b2/<script>.py`, so `scripts/b2` is on `sys.path`. Pick the import that also works under the tests' `importlib` loading, and say which in the report.
- Values the config does not hold stay as they are: `CLAUDE`, `TMUX`, `ENV_UNSET`, `LIVE_ENV_FILE`, `GIT_ENV`, the kickoff texts, `NUDGE`, the timings and `MAIN`.
- No new dependency.

## Key requirements

- **Keep the plan current:** Only the lead edits the plan, `docs/plans/b3-plan.md`. Never edit it. If the work needs more or less than this brief says, stop and say so in your report, because that changes the scope.
- **Keep the implementation simple and in scope:** This brief is the whole scope. Write the least code that meets its acceptance rules, with one test per acceptance rule and the edge cases of one rule in one table-driven test. Add no option, flag, setting or process code this brief does not name.

## Hard limits while B2 runs

- Offline only: no live calls, paid calls, deploys, grants, Genie use, warehouse use, AI Gateway calls, Codex calls or Aura resets.
- Never start the real launcher, watcher or a tmux session. Tests fake `run` and `subprocess`.
- No Docker tests. The full suite runs in CI.
- Light load: run only your own tests, by file or node id.
- B2 data is read-only, and this branch needs none of it. Never write, commit, run git or tmux against the B2 tree, `b2`, `b2-start` or the B2 sessions.
- Never write under `.git/info` or change shared git config. Never start a git gc.
- Never force-push. Push only `op/b3-launch-config`.
- Warehouse `1ad956697a680c71` is never touched.

## No stalls

- End every script or long command with `< /dev/null`. A stray prompt then gets end of input and exits.
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 900 uv run pytest tests/pharma_eval < /dev/null`. Exit code 124 means the run timed out. Report it.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- Run and probe scripts write one line per step to a log file in scratch. If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Poll GitHub at most once every 60 seconds. `ci_wait.py` already does.
