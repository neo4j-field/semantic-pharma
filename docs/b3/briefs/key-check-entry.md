# Brief: key-check-entry

Branch `op/b3-key-check-entry`. Track: Phase 3, seed list item "Key check", backlog item 9 in `docs/b3/backlog.md`.

## Goal

`scripts/live/deploy_layers.py` runs the live key check only after all four deploy calls. A round that changes only questions or keys then has to redeploy both layers to check them. Give the key check its own entry point: `deploy_layers.py --key-check-only` runs the same guard and warehouse refusals, then the key check, and makes no deploy call.

## Acceptance rules

1. **Key check only:** with `--key-check-only`, `main` does each of these as today, in order:
   - `guard.require_ready()`;
   - the settings and sign-in;
   - both shared-warehouse refusals.

   It then runs `key_check` and exits with its code. `cli.main` is never called.
2. **Refusals still stop it:** with `--key-check-only`, a guard refusal or either shared-warehouse refusal stops before the key check, as it does without the argument.
3. **No argument is unchanged:** with no argument, the deploy calls and then the key check run exactly as today.
4. **Bad argument:** any other argument exits nonzero with a usage error before the guard runs. argparse already does this.

All four go in the existing table test `test_guard_refusals_and_a_failed_deploy_stop_before_the_key_check` in `tests/scripts/test_live_deploy.py`:
- add one column for the argv `main` gets;
- add rows for `--key-check-only`: it passes, and it is refused by the guard and by each warehouse;
- add one row for a bad argument.

Rename the test only if its name no longer says what it checks.

## Paths

```paths
scripts/live/deploy_layers.py
```

Tests go in `tests/scripts/test_live_deploy.py`.

Docs: change the module docstring of `deploy_layers.py`, which says "It takes no argument". The new text says that with no argument it deploys and then key checks, and that `--key-check-only` skips the four deploy calls but keeps every refusal. No other doc. `docs/b2/` is B2's record and is never edited.

## Checks

- Run only the test file you touch, by file: `timeout 300 uv run pytest tests/scripts/test_live_deploy.py < /dev/null`.
- The fast check, `uv run python scripts/b2/fast_checks.py < /dev/null`, must say CLEAN.
- Then run `uv run mypy tests/scripts/test_live_deploy.py < /dev/null` and put its last line in the report. The fast check's mypy does not cover `tests/`.
- Push `op/b3-key-check-entry`, then run `uv run python scripts/b2/ci_wait.py op/b3-key-check-entry <full tip SHA> --worktree <your worktree> < /dev/null` in the background. CI must be fully green.

size estimate: 60 changed lines.

## Rulings already made

- **An argument, not a new script:** The entry point is one argument on the approved script. A new `scripts/live/` file would be a live script that is not on the approved allow list, and adding it is a stop rule. The allow list already admits `deploy_layers.py` with arguments.
- **argparse:** Use argparse with one `store_true` argument, `--key-check-only`, and no other option. `main` takes `argv: list[str] | None = None` and passes it to `parse_args`, so the test calls `script.main([...])`. Parse before `guard.require_ready()`.
- **Same refusals:** The key check still reads the configured warehouse through `ctx.env`, so the shared-warehouse refusals and the sign-in stay in front of it in both modes. Only the `for argv in deploy_argv()` loop is skipped.
- **Never run it live:** Never run `deploy_layers.py` itself, with or without the argument. It is a live action. Tests patch every live call, as the existing test does.
- **Line budget:** if the fast check's ratchet fails for this script's package, pay for the new lines with behavior-preserving cuts in the files you touch, and list each cut in your report. Do not pack lines to save lines. If you cannot reach CLEAN without changing behavior, stop and report.
- **Size stop line:** stop and report only if the diff passes 400 changed lines.
- Do not `git merge b3` unless the lead asks. If the lead asks, its message names the `ci_wait.py` option to use.

## Key requirements

- **Keep the plan current:** Only the lead edits the plan, `docs/plans/b3-plan.md`, so never edit it. If the work needs more or less than this brief says, stop and say so in your report, because that changes the scope.
- **Keep the implementation simple and in scope:** This brief is the whole scope. Write the least code that meets its acceptance rules. Give each acceptance rule one test, and put the edge cases of one rule in one table-driven test. Add no option, flag, setting or process code this brief does not name.

## Hard limits while B2 runs

- **Offline only:** no live calls, paid calls, deploys, grants, Genie use, warehouse use, AI Gateway calls, Codex calls or Aura resets.
- **Secrets:** never read or name `.env`, `.envrc`, `~/.databrickscfg`, `$PHARMA_SECRETS_DIR` or `~/.config/semantic-pharma`.
- **Tests:** no Docker tests, because the full suite runs in CI. Keep the load light: run only your own tests, by file or node id.
- **B2:** never write to, commit in, or run git or tmux against the B2 tree, `b2`, `b2-start` or the B2 sessions. Never read B2's sealed folder, question files or answer keys, or the B3 sealed area.
- **Data:** never write under `data/`.
- **Git:** never write under `.git/info`, change shared git config or start a git gc. Never force-push, and push only `op/b3-key-check-entry`.
- **Warehouse:** `1ad956697a680c71` is never touched.
- **Guard:** the guard refuses a bare `eval` path argument, so use `eval/config` or a full path. A denied command is a finding: report it and do not retry it another way.

## No stalls

- End every script or long command with `< /dev/null`. A stray prompt then gets end of input and exits.
- Wrap every run that can take more than a minute in `timeout`, for example `timeout 900 uv run pytest tests/pharma_eval < /dev/null`. Exit code 124 means the run timed out. Report it.
- Start shell scripts with `set -euo pipefail`.
- Never prompt. The launch env sets `GIT_EDITOR=true`, `PAGER=cat`, `GIT_TERMINAL_PROMPT=0` and no gpg signing. Use `-y` flags where a tool asks.
- Run and probe scripts write one line per step to a log file in scratch. If a background run's log gains no line for 10 minutes, check it with `ps -o pid,etime,stat,command`, stop it, and report.
- Poll GitHub at most once every 60 seconds. `ci_wait.py` already does.
